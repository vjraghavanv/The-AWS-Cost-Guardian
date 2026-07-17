# Design Document: AWS Cost Guardian

## Overview

AWS Cost Guardian is an autonomous FinOps agent that runs as a single AWS Lambda function triggered nightly by EventBridge Scheduler. It scans 11 AWS services for expensive or idle resources, sends the collected inventory to Amazon Bedrock (Nova Lite) for AI-powered cost analysis, generates an HTML report with actionable recommendations, and delivers it via SES email.

The system follows a pipeline architecture: **Trigger → Scan → Analyze → Report → Notify**. Each stage is implemented as an independent module within a single Lambda deployment, enabling isolated testing while maintaining operational simplicity.

### Key Design Decisions

1. **Single Lambda** — All stages run in one invocation to avoid orchestration complexity. The 15-minute Lambda timeout is sufficient for scanning ~11 services across multiple regions.
2. **Bedrock Nova Lite** — Chosen for low-latency, cost-effective inference with sufficient context window for resource inventory analysis.
3. **SES with SNS fallback** — Primary email delivery via SES; SNS alert if SES fails after retries.
4. **Parameter Store for config** — No secrets or configuration in code or environment variables.
5. **Multi-region scanning** — Region list stored in Parameter Store, scanned sequentially within a single invocation.

## Architecture

```mermaid
flowchart TD
    EB[EventBridge Scheduler<br/>Cron: 10 PM UTC daily] -->|Invokes| Lambda[Cost Guardian Lambda<br/>Python 3.13]
    
    Lambda --> Config[Config Loader<br/>Parameter Store]
    Lambda --> Scanner[Resource Scanner]
    Scanner -->|boto3 read-only calls| AWS[AWS Services<br/>EC2, RDS, EBS, EIPs,<br/>NAT GW, ALB/NLB, EKS,<br/>Lambda, S3, CW Logs,<br/>SageMaker]
    Scanner -->|CloudWatch metrics| CW[CloudWatch Metrics]
    Scanner -->|JSON inventory| Analyzer[Bedrock Analyzer]
    Analyzer -->|Prompt + Inventory| Bedrock[Amazon Bedrock<br/>Nova Lite]
    Bedrock -->|Analysis JSON| Analyzer
    Analyzer --> ReportGen[Report Generator]
    ReportGen -->|HTML from templates| Report[Cost Report HTML]
    Report --> Notifier[Email Notifier]
    Notifier -->|HTML email| SES[Amazon SES]
    Notifier -->|Fallback alert| SNS[Amazon SNS]
    
    Lambda --> Logs[CloudWatch Logs<br/>Structured JSON]
```

### Deployment Architecture

```mermaid
flowchart LR
    SAM[SAM Template] -->|sam deploy| Stack[CloudFormation Stack]
    Stack --> LambdaRes[Lambda Function]
    Stack --> IAM[IAM Role<br/>Read-only scoped]
    Stack --> EBRule[EventBridge Rule]
    Stack --> LogGroup[CW Log Group]
    Stack --> Params[Parameter Store<br/>Params]
    Stack --> SNSTopic[SNS Topic]
```

## Components and Interfaces

### Component Overview

| Component | Module Path | Responsibility |
|-----------|-------------|----------------|
| Config Loader | `src/config/settings.py` | Load config from Parameter Store |
| Scanner Orchestrator | `src/services/scanner.py` | Coordinate per-service scanners |
| Service Scanners | `src/services/scanners/` | Per-service resource collection |
| Bedrock Analyzer | `src/services/analyzer.py` | Send inventory to Nova Lite, parse response |
| Report Generator | `src/services/report_generator.py` | Render HTML from analysis results |
| Email Notifier | `src/services/notifier.py` | Send email via SES, fallback to SNS |
| Logger | `src/utils/logger.py` | Structured logging with correlation ID |
| Retry Utility | `src/utils/retry.py` | Exponential backoff retry decorator |
| Models | `src/models/` | Typed dataclasses for inventory and analysis |
| Prompts | `src/prompts/` | Bedrock prompt templates |
| Templates | `src/templates/` | HTML email templates |
| Lambda Handler | `src/handler.py` | Entry point, pipeline orchestration |

### Interface Definitions

#### Config Loader

```python
class Settings:
    regions: list[str]
    recipient_emails: list[str]
    sender_email: str
    sns_topic_arn: str
    s3_size_threshold_gb: float
    schedule_expression: str

def load_settings() -> Settings:
    """Load all config from Parameter Store. Raises ConfigError on failure."""
    ...
```

#### Scanner Orchestrator

```python
def scan_all_services(settings: Settings) -> ResourceInventory:
    """
    Scan all configured services across all configured regions.
    Skips failing services, logs errors, continues with remaining.
    Returns aggregated ResourceInventory.
    """
    ...
```

#### Service Scanner Interface (per-service)

```python
class BaseScanner(ABC):
    @abstractmethod
    def scan(self, region: str) -> list[ResourceItem]:
        """Scan a single service in a single region. Returns list of ResourceItems."""
        ...
    
    @abstractmethod
    def get_service_name(self) -> str:
        """Return the AWS service name for logging."""
        ...
```

#### Bedrock Analyzer

```python
def analyze_inventory(inventory: ResourceInventory) -> AnalysisResult:
    """
    Send inventory to Nova Lite for analysis.
    Retries up to 3 times with exponential backoff.
    Returns structured AnalysisResult with recommendations.
    Raises AnalysisError after all retries exhausted.
    """
    ...
```

#### Report Generator

```python
def generate_report(analysis: AnalysisResult) -> str:
    """
    Render analysis results into HTML using templates.
    Returns complete HTML string ready for email body.
    """
    ...
```

#### Email Notifier

```python
def send_report(html_body: str, settings: Settings) -> NotificationResult:
    """
    Send HTML email via SES. Retry up to 3 times.
    If SES fails after retries, publish alert to SNS.
    Returns NotificationResult indicating delivery status.
    """
    ...
```

#### Lambda Handler (Entry Point)

```python
def handler(event: dict, context: LambdaContext) -> dict:
    """
    Pipeline: load config → scan → analyze → report → notify.
    Logs execution start/end, monitors timeout threshold.
    """
    ...
```

### Interaction Sequence

```mermaid
sequenceDiagram
    participant EB as EventBridge
    participant LH as Lambda Handler
    participant CL as Config Loader
    participant SC as Scanner
    participant AZ as Analyzer
    participant BR as Bedrock Nova Lite
    participant RG as Report Generator
    participant NT as Notifier
    participant SES as Amazon SES
    participant SNS as Amazon SNS

    EB->>LH: Invoke (cron trigger)
    LH->>CL: load_settings()
    CL-->>LH: Settings
    LH->>SC: scan_all_services(settings)
    SC-->>LH: ResourceInventory
    alt Inventory is empty
        LH->>RG: generate_empty_report()
    else Inventory has resources
        LH->>AZ: analyze_inventory(inventory)
        AZ->>BR: InvokeModel(prompt + inventory)
        BR-->>AZ: Analysis JSON
        AZ-->>LH: AnalysisResult
        LH->>RG: generate_report(analysis)
    end
    RG-->>LH: HTML string
    LH->>NT: send_report(html, settings)
    NT->>SES: SendEmail
    alt SES fails after retries
        NT->>SNS: Publish alert
    end
    NT-->>LH: NotificationResult
```

## Data Models

### ResourceItem

```python
@dataclass
class ResourceItem:
    resource_id: str
    service: str  # e.g., "EC2", "RDS", "EBS"
    resource_type: str  # e.g., "t3.medium", "gp3", "db.r5.large"
    region: str
    state: str  # e.g., "running", "stopped", "available"
    utilization_metrics: dict[str, float]  # e.g., {"cpu_avg": 2.3, "network_in": 0.0}
    estimated_monthly_cost: float
    tags: dict[str, str]
    created_at: str | None  # ISO 8601
    last_activity: str | None  # ISO 8601
```

### ResourceInventory

```python
@dataclass
class ResourceInventory:
    scan_timestamp: str  # ISO 8601
    regions_scanned: list[str]
    services_scanned: list[str]
    services_failed: list[str]
    items: list[ResourceItem]
    total_estimated_monthly_cost: float
```

### Recommendation

```python
@dataclass
class Recommendation:
    resource_id: str
    service: str
    observation: str  # Plain English description of finding
    recommendation: str  # Suggested action
    estimated_monthly_savings: float
    priority: str  # "High", "Medium", "Low"
    risk: str  # "Low", "Medium", "High" — risk of taking the action
    reason: str  # Why this is recommended
```

### AnalysisResult

```python
@dataclass
class AnalysisResult:
    scan_timestamp: str
    total_estimated_monthly_savings: float
    idle_resources: list[Recommendation]
    underutilized_resources: list[Recommendation]
    top_actions: list[Recommendation]  # Top 5 by savings
    all_recommendations: list[Recommendation]
    summary: str  # AI-generated executive summary
```

### NotificationResult

```python
@dataclass
class NotificationResult:
    success: bool
    delivery_method: str  # "ses" or "sns_fallback"
    message_id: str | None
    error: str | None
```

### Settings

```python
@dataclass
class Settings:
    regions: list[str]
    recipient_emails: list[str]
    sender_email: str
    sns_topic_arn: str
    s3_size_threshold_gb: float
    lambda_timeout_seconds: int
```


## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Scanner invocation coverage

*For any* configuration with N regions and M registered service scanners, the scanner orchestrator should invoke each scanner exactly once per region, resulting in N × M total invocations.

**Validates: Requirements 2.1, 2.5**

### Property 2: Utilization metrics populated for applicable resources

*For any* resource item produced by a service scanner that supports CloudWatch metrics, the `utilization_metrics` field should be a non-empty dictionary containing at least one metric key-value pair.

**Validates: Requirements 2.2**

### Property 3: ResourceInventory serialization round-trip

*For any* valid ResourceInventory object, serializing it to JSON and deserializing it back should produce an equivalent ResourceInventory with all fields preserved (resource_id, service, resource_type, region, state, utilization_metrics, estimated_monthly_cost).

**Validates: Requirements 2.3**

### Property 4: Fault tolerance — failing services do not block others

*For any* subset of service scanners that raise exceptions during scanning, the scanner orchestrator should still return results from all non-failing scanners, and the failed services should appear in `services_failed`.

**Validates: Requirements 2.4**

### Property 5: Non-empty inventory triggers Bedrock analysis

*For any* ResourceInventory with at least one item, the pipeline should invoke the Bedrock API. For any empty ResourceInventory (zero items), the pipeline should skip Bedrock invocation entirely.

**Validates: Requirements 3.1, 3.5**

### Property 6: Bedrock response parsing produces complete AnalysisResult

*For any* valid JSON response from Nova Lite containing recommendation data, parsing it should produce an AnalysisResult where every Recommendation has non-empty resource_id, service, observation, recommendation, priority (one of "High", "Medium", "Low"), risk, reason, and a non-negative estimated_monthly_savings.

**Validates: Requirements 3.2**

### Property 7: Retry exhaustion raises error

*For any* operation wrapped in the retry utility configured for max N retries, if the operation fails N+1 consecutive times, the utility should raise an error. If the operation succeeds on any attempt ≤ N+1, the utility should return the successful result.

**Validates: Requirements 3.4, 5.3**

### Property 8: Report contains all required sections

*For any* valid AnalysisResult with at least one recommendation, the generated HTML report should contain: total estimated monthly savings value, at most 5 top action items, an idle resources section, an underutilized resources section, and each recommendation's priority and risk level.

**Validates: Requirements 4.1, 4.2**

### Property 9: Currency formatting

*For any* non-negative float value, the currency formatter should produce a string matching the pattern `$X.XX` (USD with exactly two decimal places).

**Validates: Requirements 4.4**

### Property 10: Notifier uses correct SES parameters from settings

*For any* Settings object with sender_email and recipient_emails, and any non-empty HTML body, the SES send call should use the configured sender as the source and all configured recipients as destinations.

**Validates: Requirements 5.1, 5.2**

### Property 11: SES failure triggers SNS fallback

*For any* Settings with a configured sns_topic_arn, if SES delivery fails after all retry attempts, the notifier should publish an alert to the configured SNS topic ARN.

**Validates: Requirements 5.4**

### Property 12: Structured log entries contain required fields

*For any* log entry emitted by the system, it should contain the fields: correlation_id (non-empty string), timestamp (ISO 8601), service_name, and level (one of DEBUG, INFO, WARNING, ERROR).

**Validates: Requirements 7.3**

### Property 13: Timeout warning at 80% threshold

*For any* execution where elapsed time exceeds 80% of the configured Lambda timeout, the system should emit a WARNING-level log entry indicating timeout risk. For any execution below 80%, no such warning should be emitted.

**Validates: Requirements 7.4**

### Property 14: Exception logging includes stack trace

*For any* unhandled exception that occurs during pipeline execution, the error handler should produce a log entry containing the full exception type, message, and stack trace.

**Validates: Requirements 7.2**

## Error Handling

### Error Hierarchy

```python
class CostGuardianError(Exception):
    """Base exception for all Cost Guardian errors."""
    pass

class ConfigError(CostGuardianError):
    """Failed to load configuration from Parameter Store."""
    pass

class ScannerError(CostGuardianError):
    """Error during resource scanning (per-service, non-fatal)."""
    service: str
    region: str

class AnalysisError(CostGuardianError):
    """Bedrock API failure after all retries exhausted."""
    pass

class NotificationError(CostGuardianError):
    """SES delivery failure after all retries (before SNS fallback)."""
    pass
```

### Error Handling Strategy

| Stage | Error Type | Behavior |
|-------|-----------|----------|
| Config Load | ConfigError | Log error, halt execution, no report sent |
| Service Scan | ScannerError | Log error, skip service, continue with others |
| Bedrock Call | AnalysisError | Retry 3×, then log error, halt report generation |
| Report Gen | Exception | Log error, halt — no partial reports sent |
| SES Send | NotificationError | Retry 3×, then fall back to SNS alert |
| SNS Fallback | Exception | Log error — last resort, nothing more to do |

### Retry Configuration

```python
RETRY_CONFIG = {
    "bedrock": {"max_retries": 3, "base_delay": 1.0, "max_delay": 30.0},
    "ses": {"max_retries": 3, "base_delay": 1.0, "max_delay": 30.0},
    "scheduler": {"max_retries": 2, "base_delay": 60.0, "max_delay": 300.0},  # EventBridge config
}
```

### Timeout Monitoring

The handler tracks elapsed time and logs a warning when execution reaches 80% of the Lambda timeout. This provides early warning without requiring premature termination — the pipeline continues but operators are alerted to tune timeouts if needed.

## Testing Strategy

### Dual Testing Approach

The system uses both unit tests and property-based tests for comprehensive coverage:

- **Unit tests** (pytest): Verify specific examples, edge cases, integration points, and error conditions
- **Property tests** (hypothesis): Verify universal properties across randomly generated inputs

### Property-Based Testing Configuration

- **Library**: [Hypothesis](https://hypothesis.readthedocs.io/) for Python
- **Minimum iterations**: 100 per property test (`@settings(max_examples=100)`)
- **Each property test MUST reference its design property with a comment tag**
- **Tag format**: `# Feature: aws-cost-guardian, Property {number}: {property_text}`
- **Each correctness property MUST be implemented by a SINGLE property-based test**

### Test Organization

```
tests/
├── unit/
│   ├── test_config_loader.py       # Config loading, missing params, malformed values
│   ├── test_scanners/
│   │   ├── test_ec2_scanner.py     # EC2 collection success + API errors
│   │   ├── test_rds_scanner.py     # RDS collection success + API errors
│   │   ├── test_ebs_scanner.py     # EBS collection success + API errors
│   │   └── ...                     # One per service scanner
│   ├── test_analyzer.py            # Bedrock call success, parsing, retry, empty inventory
│   ├── test_report_generator.py    # HTML rendering, template loading, currency format
│   ├── test_notifier.py            # SES success, retry, SNS fallback
│   └── test_handler.py             # Pipeline orchestration, timeout monitoring
├── property/
│   ├── test_scanner_coverage.py    # Properties 1, 2, 4, 5
│   ├── test_serialization.py       # Property 3
│   ├── test_analyzer_parsing.py    # Property 6
│   ├── test_retry.py               # Property 7
│   ├── test_report.py              # Properties 8, 9
│   ├── test_notifier.py            # Properties 10, 11
│   └── test_logging.py             # Properties 12, 13, 14
└── conftest.py                     # Shared fixtures, Hypothesis strategies
```

### Hypothesis Strategies (Generators)

Key custom strategies needed:

- `resource_items()` — Generate random ResourceItem instances with valid service/type/state combinations
- `resource_inventories()` — Generate ResourceInventory with 0–50 items across random regions
- `analysis_results()` — Generate AnalysisResult with random recommendations
- `recommendations()` — Generate Recommendation with valid priority/risk values
- `settings()` — Generate valid Settings objects with random email lists, regions
- `bedrock_responses()` — Generate valid JSON strings matching expected Bedrock output schema

### Unit Test Focus Areas

- **Scanners**: Mock boto3 clients, verify correct API calls, handle pagination, handle throttling
- **Analyzer**: Mock Bedrock client, verify prompt construction, test malformed response handling
- **Report Generator**: Verify HTML structure with known inputs, test empty/minimal analysis cases
- **Notifier**: Mock SES/SNS clients, verify retry behavior, test fallback trigger
- **Handler**: Mock all components, verify pipeline ordering, test timeout monitoring logic

### Test Dependencies

```
pytest>=8.0
hypothesis>=6.100
moto>=5.0          # AWS service mocking
pytest-cov>=5.0    # Coverage reporting
```
