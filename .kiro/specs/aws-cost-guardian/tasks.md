# Implementation Plan: AWS Cost Guardian

## Overview

Implement an autonomous AI-powered FinOps agent as a single AWS Lambda function (Python 3.13) that scans 11 AWS services nightly, analyzes resource utilization via Amazon Bedrock (Nova Lite), generates an HTML cost optimization report, and delivers it via SES email. The implementation follows a pipeline architecture with modular components, deployed via AWS SAM.

## Tasks

- [x] 1. Project scaffolding and configuration
  - [x] 1.1 Create project directory structure and initial files
    - Create `src/`, `src/config/`, `src/services/`, `src/services/scanners/`, `src/models/`, `src/prompts/`, `src/templates/`, `src/utils/`, `tests/`, `tests/unit/`, `tests/unit/test_scanners/`, `tests/property/`
    - Create `__init__.py` files for all Python packages
    - Create `requirements.txt` with runtime dependencies (boto3)
    - Create `requirements-dev.txt` with test dependencies (pytest>=8.0, hypothesis>=6.100, moto>=5.0, pytest-cov>=5.0)
    - _Requirements: 9.1, 8.4_

  - [x] 1.2 Create custom exception hierarchy
    - Implement `src/models/exceptions.py` with `CostGuardianError`, `ConfigError`, `ScannerError`, `AnalysisError`, `NotificationError`
    - _Requirements: 7.2_

- [x] 2. Data models
  - [x] 2.1 Implement data model classes
    - Create `src/models/resources.py` with `ResourceItem` and `ResourceInventory` dataclasses
    - Create `src/models/analysis.py` with `Recommendation`, `AnalysisResult`, and `NotificationResult` dataclasses
    - Create `src/models/settings.py` with `Settings` dataclass
    - All fields typed per design document specifications
    - _Requirements: 2.3, 9.3_

  - [ ]* 2.2 Write property test for ResourceInventory serialization round-trip
    - **Property 3: ResourceInventory serialization round-trip**
    - **Validates: Requirements 2.3**

- [x] 3. Utility modules
  - [x] 3.1 Implement structured logger
    - Create `src/utils/logger.py` with structured JSON logging
    - Include correlation_id, timestamp (ISO 8601), service_name, and level fields on every log entry
    - Implement `get_logger(correlation_id, service_name)` factory function
    - _Requirements: 7.1, 7.3_

  - [x] 3.2 Implement retry utility with exponential backoff
    - Create `src/utils/retry.py` with configurable max_retries, base_delay, max_delay
    - Implement as a decorator that can wrap any function
    - Support exponential backoff with jitter
    - _Requirements: 3.4, 5.3_

  - [ ]* 3.3 Write property test for retry exhaustion behavior
    - **Property 7: Retry exhaustion raises error**
    - **Validates: Requirements 3.4, 5.3**

  - [ ]* 3.4 Write property test for structured log entries
    - **Property 12: Structured log entries contain required fields**
    - **Validates: Requirements 7.3**

- [x] 4. Config loader
  - [x] 4.1 Implement config loader from Parameter Store
    - Create `src/config/settings.py` with `load_settings()` function
    - Retrieve regions, recipient_emails, sender_email, sns_topic_arn, s3_size_threshold_gb, lambda_timeout_seconds from Parameter Store
    - Raise `ConfigError` on missing or malformed parameters
    - _Requirements: 6.2, 6.3_

  - [ ]* 4.2 Write unit tests for config loader
    - Test successful loading with moto SSM mock
    - Test missing parameters raise ConfigError
    - Test malformed values handling
    - _Requirements: 6.2_

- [x] 5. Service scanners
  - [x] 5.1 Implement BaseScanner abstract class
    - Create `src/services/scanners/base.py` with `BaseScanner` ABC defining `scan(region)` and `get_service_name()` methods
    - _Requirements: 9.2_

  - [x] 5.2 Implement EC2 scanner
    - Create `src/services/scanners/ec2_scanner.py`
    - Collect instance metadata: instance_id, instance_type, state, tags, launch_time
    - Retrieve CPU utilization and network metrics from CloudWatch
    - _Requirements: 2.1, 2.2_

  - [x] 5.3 Implement RDS scanner
    - Create `src/services/scanners/rds_scanner.py`
    - Collect DB instance metadata: identifier, class, engine, status, multi-AZ
    - Retrieve CPU, connections, and storage metrics from CloudWatch
    - _Requirements: 2.1, 2.2_

  - [x] 5.4 Implement EBS scanner
    - Create `src/services/scanners/ebs_scanner.py`
    - Collect volume metadata: volume_id, type, size, state, attachments
    - Retrieve read/write IOPS metrics from CloudWatch
    - _Requirements: 2.1, 2.2_

  - [x] 5.5 Implement Elastic IP scanner
    - Create `src/services/scanners/eip_scanner.py`
    - Collect EIP metadata: allocation_id, association status, public IP
    - Identify unattached Elastic IPs
    - _Requirements: 2.1_

  - [x] 5.6 Implement NAT Gateway scanner
    - Create `src/services/scanners/nat_gateway_scanner.py`
    - Collect NAT Gateway metadata: id, state, subnet, VPC
    - Retrieve bytes processed metrics from CloudWatch
    - _Requirements: 2.1, 2.2_

  - [x] 5.7 Implement Load Balancer scanner
    - Create `src/services/scanners/lb_scanner.py`
    - Collect ALB/NLB metadata: ARN, type, state, target groups
    - Retrieve request count and active connection metrics from CloudWatch
    - _Requirements: 2.1, 2.2_

  - [x] 5.8 Implement EKS scanner
    - Create `src/services/scanners/eks_scanner.py`
    - Collect cluster metadata: name, status, version, node groups
    - _Requirements: 2.1_

  - [x] 5.9 Implement Lambda scanner
    - Create `src/services/scanners/lambda_scanner.py`
    - Collect function metadata: name, runtime, memory, timeout, last modified
    - Retrieve invocation count and duration metrics from CloudWatch
    - _Requirements: 2.1, 2.2_

  - [x] 5.10 Implement S3 scanner
    - Create `src/services/scanners/s3_scanner.py`
    - Collect bucket metadata: name, region, creation date
    - Filter buckets exceeding configurable size threshold (from Settings)
    - Retrieve bucket size metrics from CloudWatch
    - _Requirements: 2.1_

  - [x] 5.11 Implement CloudWatch Logs scanner
    - Create `src/services/scanners/cloudwatch_logs_scanner.py`
    - Collect log group metadata: name, retention, stored bytes
    - Identify log groups with no retention policy or excessive storage
    - _Requirements: 2.1_

  - [x] 5.12 Implement SageMaker scanner
    - Create `src/services/scanners/sagemaker_scanner.py`
    - Collect endpoint metadata: name, instance type, instance count, status
    - Retrieve CPU utilization metrics from CloudWatch
    - _Requirements: 2.1, 2.2_

  - [ ]* 5.13 Write unit tests for EC2 scanner
    - Test successful collection with moto EC2 mock
    - Test API error handling
    - _Requirements: 10.1_

  - [ ]* 5.14 Write property test for utilization metrics population
    - **Property 2: Utilization metrics populated for applicable resources**
    - **Validates: Requirements 2.2**

- [x] 6. Scanner orchestrator
  - [x] 6.1 Implement scanner orchestrator
    - Create `src/services/scanner.py` with `scan_all_services(settings)` function
    - Register all 11 service scanners
    - Iterate over all regions × scanners, collecting results
    - Catch per-scanner exceptions, log errors, populate `services_failed`
    - Aggregate results into `ResourceInventory`
    - _Requirements: 2.1, 2.4, 2.5_

  - [ ]* 6.2 Write property test for scanner invocation coverage
    - **Property 1: Scanner invocation coverage**
    - **Validates: Requirements 2.1, 2.5**

  - [ ]* 6.3 Write property test for fault tolerance
    - **Property 4: Fault tolerance — failing services do not block others**
    - **Validates: Requirements 2.4**

- [x] 7. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 8. Bedrock analyzer
  - [x] 8.1 Create Bedrock prompt template
    - Create `src/prompts/analysis_prompt.py` with prompt template
    - Prompt instructs Nova Lite to return JSON with idle resources, underutilized resources, recommendations, estimated savings, priority, risk, and reason
    - Template accepts serialized ResourceInventory
    - _Requirements: 3.2, 3.3_

  - [x] 8.2 Implement Bedrock analyzer
    - Create `src/services/analyzer.py` with `analyze_inventory(inventory)` function
    - Serialize inventory to JSON, inject into prompt template
    - Call Bedrock InvokeModel API with Nova Lite model ID
    - Parse response JSON into AnalysisResult dataclass
    - Use retry decorator (3 retries with exponential backoff)
    - Raise AnalysisError after retries exhausted
    - Handle empty inventory: skip Bedrock call, return empty AnalysisResult
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5_

  - [ ]* 8.3 Write property test for Bedrock response parsing
    - **Property 6: Bedrock response parsing produces complete AnalysisResult**
    - **Validates: Requirements 3.2**

  - [ ]* 8.4 Write property test for non-empty inventory triggers analysis
    - **Property 5: Non-empty inventory triggers Bedrock analysis**
    - **Validates: Requirements 3.1, 3.5**

  - [ ]* 8.5 Write unit tests for analyzer
    - Test successful Bedrock call and response parsing
    - Test retry behavior on API failure
    - Test empty inventory skip logic
    - _Requirements: 10.2_

- [x] 9. Report generator
  - [x] 9.1 Create HTML email template
    - Create `src/templates/report.html` with Jinja2-compatible template
    - Include sections: executive summary, total savings, top 5 actions, idle resources table, underutilized resources table, per-recommendation priority and risk badges
    - _Requirements: 4.1, 4.2, 4.3_

  - [x] 9.2 Implement report generator
    - Create `src/services/report_generator.py` with `generate_report(analysis)` function
    - Load HTML template from templates directory
    - Implement USD currency formatter (pattern: `$X.XX`)
    - Render template with AnalysisResult data
    - Implement `generate_empty_report()` for empty inventory case
    - _Requirements: 4.1, 4.2, 4.3, 4.4_

  - [ ]* 9.3 Write property test for report required sections
    - **Property 8: Report contains all required sections**
    - **Validates: Requirements 4.1, 4.2**

  - [ ]* 9.4 Write property test for currency formatting
    - **Property 9: Currency formatting**
    - **Validates: Requirements 4.4**

  - [ ]* 9.5 Write unit tests for report generator
    - Test HTML rendering with sample AnalysisResult
    - Test empty report generation
    - Test currency formatting edge cases
    - _Requirements: 10.3_

- [x] 10. Email notifier
  - [x] 10.1 Implement email notifier with SNS fallback
    - Create `src/services/notifier.py` with `send_report(html_body, settings)` function
    - Send HTML email via SES using sender_email and recipient_emails from Settings
    - Use retry decorator (3 retries with exponential backoff)
    - On SES failure after retries, publish alert to SNS topic ARN from Settings
    - Return NotificationResult with delivery status
    - _Requirements: 5.1, 5.2, 5.3, 5.4_

  - [ ]* 10.2 Write property test for SES parameter usage
    - **Property 10: Notifier uses correct SES parameters from settings**
    - **Validates: Requirements 5.1, 5.2**

  - [ ]* 10.3 Write property test for SNS fallback
    - **Property 11: SES failure triggers SNS fallback**
    - **Validates: Requirements 5.4**

  - [ ]* 10.4 Write unit tests for notifier
    - Test successful SES delivery
    - Test SES retry behavior
    - Test SNS fallback on SES failure
    - _Requirements: 10.4_

- [x] 11. Lambda handler
  - [x] 11.1 Implement Lambda handler with pipeline orchestration
    - Create `src/handler.py` with `handler(event, context)` function
    - Implement pipeline: load_settings → scan_all_services → analyze_inventory → generate_report → send_report
    - Generate correlation_id at start, pass to logger
    - Log execution start/end times, services scanned, resources found
    - Implement timeout monitoring: log WARNING at 80% of configured timeout
    - Handle empty inventory branch (skip analysis, generate empty report)
    - Catch and log unhandled exceptions with full stack trace
    - _Requirements: 1.2, 7.1, 7.2, 7.4_

  - [ ]* 11.2 Write property test for timeout warning
    - **Property 13: Timeout warning at 80% threshold**
    - **Validates: Requirements 7.4**

  - [ ]* 11.3 Write property test for exception logging
    - **Property 14: Exception logging includes stack trace**
    - **Validates: Requirements 7.2**

  - [ ]* 11.4 Write unit tests for handler
    - Test full pipeline success path (mock all components)
    - Test pipeline ordering
    - Test timeout monitoring logic
    - Test empty inventory branch
    - _Requirements: 10.1, 10.2_

- [x] 12. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 13. AWS SAM template
  - [x] 13.1 Create SAM template with all infrastructure resources
    - Create `template.yaml` with:
    - Lambda function (Python 3.13 runtime, 512MB memory, 900s timeout)
    - IAM role with read-only permissions scoped to EC2, RDS, EBS, ELB, EKS, Lambda, S3, CloudWatch, SageMaker, Bedrock, SES, SNS, SSM
    - EventBridge Scheduler rule (cron: 0 22 * * ? *) with 2 retries
    - CloudWatch Log Group with 30-day retention
    - Parameter Store parameters (regions, recipient emails, sender email, SNS topic ARN, S3 size threshold)
    - SNS Topic for failure alerts
    - Configurable parameters: ScheduleExpression, RecipientEmails, ScanRegions, S3SizeThresholdGB
    - Stack outputs: Lambda ARN, Log Group name, SNS Topic ARN
    - _Requirements: 8.1, 8.2, 8.3, 8.4, 1.1, 1.3, 6.1, 6.4_

- [x] 14. Integration wiring and final validation
  - [x] 14.1 Create conftest.py with shared fixtures and Hypothesis strategies
    - Create `tests/conftest.py` with Hypothesis strategies: `resource_items()`, `resource_inventories()`, `analysis_results()`, `recommendations()`, `settings()`, `bedrock_responses()`
    - Add shared pytest fixtures for moto mocks and common test data
    - _Requirements: 10.1, 10.2, 10.3, 10.4_

  - [x] 14.2 Wire scanner registration in orchestrator
    - Ensure all 11 scanners are registered in the orchestrator module
    - Verify imports and module structure are connected end-to-end
    - _Requirements: 2.1, 9.2_

- [x] 15. Final checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation between major phases
- Property tests validate universal correctness properties from the design document
- Unit tests validate specific examples and error conditions
- All AWS interactions use boto3 with moto mocks in tests — no real AWS calls during testing
