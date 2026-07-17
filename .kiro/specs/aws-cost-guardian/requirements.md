# Requirements Document

## Introduction

AWS Cost Guardian is an autonomous AI-powered FinOps agent that executes on a nightly schedule to scan an AWS account for expensive or idle resources, estimate unnecessary costs, generate AI-powered recommendations using Amazon Bedrock (Nova Lite), and deliver a human-friendly cost optimization report via email. The system follows serverless architecture using AWS SAM, Python 3.13, and AWS Well-Architected best practices.

## Glossary

- **Scanner**: The AWS Lambda function responsible for collecting resource inventory data from AWS services using boto3
- **Analyzer**: The component that sends resource inventory to Amazon Bedrock (Nova Lite) for cost analysis and recommendation generation
- **Report_Generator**: The component that formats analysis results into a human-readable HTML email report
- **Notifier**: The component responsible for delivering the generated report via Amazon SES email
- **Resource_Inventory**: A JSON document containing metadata about scanned AWS resources including utilization metrics
- **Cost_Report**: The final HTML email containing findings, recommendations, estimated savings, and priority levels
- **Scheduler**: The Amazon EventBridge Scheduler rule that triggers the Scanner Lambda on a nightly schedule
- **Parameter_Store**: AWS Systems Manager Parameter Store used for storing configuration values
- **Nova_Lite**: Amazon Bedrock foundation model (Amazon Nova Lite) used for analyzing resource data and generating recommendations

## Requirements

### Requirement 1: Scheduled Execution

**User Story:** As a cloud operations engineer, I want the cost guardian to run automatically every night, so that I receive daily cost optimization insights without manual intervention.

#### Acceptance Criteria

1. THE Scheduler SHALL trigger the Scanner Lambda function at 10:00 PM UTC daily
2. WHEN the Scheduler triggers the Scanner, THE Scanner SHALL begin resource inventory collection within 30 seconds
3. IF the Scanner fails to start after the Scheduler trigger, THEN THE Scheduler SHALL retry execution up to 2 additional times with exponential backoff

### Requirement 2: Resource Inventory Collection

**User Story:** As a cloud operations engineer, I want the scanner to collect resource data from multiple AWS services, so that I have complete visibility into potentially wasteful spending.

#### Acceptance Criteria

1. WHEN the Scanner executes, THE Scanner SHALL collect resource metadata from EC2 instances, RDS instances, EBS volumes, Elastic IPs, NAT Gateways, Load Balancers, EKS clusters, Lambda functions, S3 buckets exceeding a configurable size threshold, CloudWatch Logs groups, and SageMaker endpoints
2. WHEN the Scanner collects resource data, THE Scanner SHALL retrieve utilization metrics from CloudWatch for each applicable resource
3. WHEN the Scanner completes collection, THE Scanner SHALL produce a Resource_Inventory in JSON format containing resource identifiers, types, states, regions, utilization metrics, and estimated costs
4. IF a service API call fails during collection, THEN THE Scanner SHALL log the error, skip the failing service, and continue scanning remaining services
5. THE Scanner SHALL support scanning resources across multiple AWS Regions as defined in Parameter_Store configuration

### Requirement 3: AI-Powered Cost Analysis

**User Story:** As a cloud operations engineer, I want AI to analyze my resource inventory and identify optimization opportunities, so that I receive expert-level FinOps recommendations without manual analysis.

#### Acceptance Criteria

1. WHEN the Scanner produces a Resource_Inventory, THE Analyzer SHALL send the inventory data to Nova_Lite via Amazon Bedrock API for analysis
2. WHEN Nova_Lite returns analysis results, THE Analyzer SHALL extract idle resources, underutilized resources, estimated monthly savings, cost optimization recommendations, priority levels (High, Medium, Low), and risk assessments for each recommendation
3. THE Analyzer SHALL instruct Nova_Lite to explain findings in simple English, including resource identifier, observation, recommendation, estimated monthly savings, priority, and reason
4. IF the Bedrock API call fails, THEN THE Analyzer SHALL retry up to 3 times with exponential backoff before logging the failure and halting report generation
5. IF the Resource_Inventory is empty, THEN THE Analyzer SHALL skip AI analysis and generate a report indicating no resources were found

### Requirement 4: Report Generation

**User Story:** As a cloud operations engineer, I want a clear and actionable HTML report, so that I can quickly understand cost issues and take corrective action.

#### Acceptance Criteria

1. WHEN the Analyzer completes analysis, THE Report_Generator SHALL produce a Cost_Report in HTML format
2. THE Report_Generator SHALL include in the Cost_Report: a summary of total estimated monthly savings, top 5 recommended actions to reduce costs, a categorized list of idle resources, a categorized list of underutilized resources, and individual recommendations with priority and risk levels
3. THE Report_Generator SHALL use HTML email templates stored in the project templates directory
4. WHEN generating the Cost_Report, THE Report_Generator SHALL format currency values in USD with two decimal places

### Requirement 5: Email Notification

**User Story:** As a cloud operations engineer, I want the report delivered to my email inbox, so that I can review cost optimization recommendations each morning.

#### Acceptance Criteria

1. WHEN the Report_Generator produces a Cost_Report, THE Notifier SHALL send the report as an HTML email via Amazon SES to recipient addresses configured in Parameter_Store
2. WHEN the Notifier sends an email, THE Notifier SHALL use a verified SES sender identity configured in Parameter_Store
3. IF the SES API call fails, THEN THE Notifier SHALL retry up to 3 times with exponential backoff before logging the failure
4. IF SES delivery fails after all retries, THEN THE Notifier SHALL publish an alert to an SNS topic configured in Parameter_Store

### Requirement 6: Security and IAM

**User Story:** As a security engineer, I want the system to follow least-privilege principles, so that the agent has only the permissions necessary to perform its scanning duties.

#### Acceptance Criteria

1. THE Scanner SHALL use IAM roles with read-only permissions scoped to the specific AWS services being scanned
2. THE Scanner SHALL retrieve all configuration values (recipient emails, region list, size thresholds) from Parameter_Store at runtime
3. THE Scanner SHALL contain no hardcoded credentials, API keys, or secrets in source code or environment variables
4. THE Scanner SHALL use IAM role-based authentication for all AWS service interactions

### Requirement 7: Observability and Error Handling

**User Story:** As a cloud operations engineer, I want comprehensive logging and error handling, so that I can troubleshoot failures and monitor system health.

#### Acceptance Criteria

1. THE Scanner SHALL log all execution events, including start time, end time, services scanned, resources found, and errors encountered, to a dedicated CloudWatch Log Group
2. WHEN an unhandled exception occurs during execution, THE Scanner SHALL log the full stack trace and error context to CloudWatch Logs
3. THE Scanner SHALL set structured log fields including correlation ID, timestamp, service name, and log level for every log entry
4. IF the total Lambda execution exceeds 80% of the configured timeout, THEN THE Scanner SHALL log a warning indicating potential timeout risk

### Requirement 8: Infrastructure as Code

**User Story:** As a DevOps engineer, I want the entire infrastructure defined as code using AWS SAM, so that the system is reproducible, version-controlled, and deployable via CI/CD.

#### Acceptance Criteria

1. THE SAM_Template SHALL define the Lambda function, IAM roles, EventBridge Scheduler rule, SES permissions, CloudWatch Log Group, Parameter Store parameters, and SNS topic
2. THE SAM_Template SHALL expose configurable parameters for schedule expression, recipient email addresses, AWS Regions to scan, and resource size thresholds
3. THE SAM_Template SHALL produce stack outputs including the Lambda function ARN, CloudWatch Log Group name, and SNS topic ARN
4. THE SAM_Template SHALL use Python 3.13 runtime for the Lambda function

### Requirement 9: Modular Architecture

**User Story:** As a developer, I want a clean modular project structure, so that the codebase is maintainable, testable, and extensible.

#### Acceptance Criteria

1. THE Scanner SHALL organize source code into separate directories for configuration, services, models, prompts, utilities, templates, tests, and infrastructure
2. THE Scanner SHALL implement each AWS service scanner as an independent service module that can be tested in isolation
3. THE Scanner SHALL define data models for resource inventory items and analysis results as structured Python classes

### Requirement 10: Testability

**User Story:** As a developer, I want comprehensive unit tests, so that I can validate the system behavior and prevent regressions.

#### Acceptance Criteria

1. THE Scanner SHALL include unit tests for each service scanner module covering successful collection and error scenarios
2. THE Scanner SHALL include unit tests for the Analyzer module covering successful analysis and Bedrock API failure scenarios
3. THE Scanner SHALL include unit tests for the Report_Generator module covering HTML template rendering with sample data
4. THE Scanner SHALL include unit tests for the Notifier module covering successful delivery and SES failure scenarios
