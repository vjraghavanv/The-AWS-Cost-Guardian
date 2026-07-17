# 🛡️ AWS Cost Guardian

**An autonomous AI-powered FinOps agent that scans your AWS account nightly and delivers actionable cost optimization recommendations to your inbox — zero human intervention required.**

Built for the [AWS Builder Center Weekend Agent Challenge](https://builder.aws.com/content/3GY8Y1B3slyrFHJowSjuOoSeTp7/another-weekend-challenge-build-an-always-on-agent-get-a-jacket) `#agents`

---

## 🎯 What It Does

Every night at 10 PM UTC, Cost Guardian autonomously:

1. **Scans** 11 AWS services across your configured regions for idle, underutilized, or expensive resources
2. **Analyzes** the collected inventory using Amazon Bedrock (Nova Lite) to generate prioritized recommendations
3. **Generates** a styled HTML report with estimated savings, risk assessments, and actionable next steps
4. **Delivers** the report to your email via Amazon SES

You wake up, check your inbox, and know exactly where your AWS spend is being wasted — without opening a single console page.

---

## 🏗️ Architecture

```
EventBridge Scheduler (cron: 10 PM UTC)
        │
        ▼
┌─────────────────────────────────────────────┐
│       Cost Guardian Lambda (Python 3.12)     │
│                                             │
│  Config Loader ──→ Parameter Store (SSM)    │
│       │                                     │
│       ▼                                     │
│  Scanner Orchestrator                       │
│    └── 11 Service Scanners (boto3)          │
│    └── CloudWatch Metrics                   │
│       │                                     │
│       ▼                                     │
│  Bedrock Analyzer (Nova Lite)               │
│    └── JSON prompt → structured response    │
│       │                                     │
│       ▼                                     │
│  Report Generator (Jinja2 HTML)             │
│       │                                     │
│       ▼                                     │
│  Notifier                                   │
│    └── SES (primary) → SNS (fallback)       │
└─────────────────────────────────────────────┘
        │
        ▼
   📧 Cost Report → Your Inbox
```

---

## 📊 Services Scanned

| Service | What's Detected |
|---------|----------------|
| **EC2** | Idle/stopped instances, low CPU utilization |
| **RDS** | Oversized instances, low connection count |
| **EBS** | Unattached volumes, low IOPS usage |
| **Elastic IPs** | Unassociated EIPs ($3.65/mo wasted each) |
| **NAT Gateways** | Low bytes processed |
| **Load Balancers** | ALB/NLB with zero request count |
| **EKS** | Cluster and node group metadata |
| **Lambda** | Functions with zero invocations |
| **S3** | Buckets exceeding configurable size threshold |
| **CloudWatch Logs** | Log groups with no retention policy |
| **SageMaker** | Idle endpoints with low CPU utilization |

---

## 🚀 Quick Start

### Prerequisites

- AWS account with CLI configured
- [SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html) installed
- Amazon Bedrock Nova Lite model access enabled in your region
- A verified email address in Amazon SES

### Deploy

```bash
# Clone the repo
git clone https://github.com/YOUR_USERNAME/aws-cost-guardian.git
cd aws-cost-guardian

# Package the Lambda
pip install --target .package jinja2
zip -r9 lambda-package.zip src/
cd .package && zip -r9 ../lambda-package.zip jinja2/ markupsafe/ && cd ..

# Upload to S3
aws s3 mb s3://cost-guardian-deploy-$(aws sts get-caller-identity --query Account --output text)
aws s3 cp lambda-package.zip s3://cost-guardian-deploy-$(aws sts get-caller-identity --query Account --output text)/lambda-package.zip

# Deploy the stack
sam deploy \
  --template-file template.yaml \
  --stack-name CostGuardianStack \
  --capabilities CAPABILITY_NAMED_IAM \
  --resolve-s3 \
  --parameter-overrides \
    RecipientEmails="your-email@gmail.com" \
    SenderEmail="your-email@gmail.com" \
    ScanRegions="us-east-1"
```

### Verify SES Email (if in sandbox)

```bash
aws ses verify-email-identity --email-address your-email@gmail.com
# Click the verification link in your inbox
```

### Trigger Manually (don't wait until 10 PM)

```bash
aws lambda invoke \
  --function-name CostGuardianFunction \
  --payload '{}' \
  /tmp/output.json

cat /tmp/output.json
# {"statusCode": 200, "body": {"resources_found": 60, "notification_success": true}}
```

---

## 📁 Project Structure

```
├── src/
│   ├── handler.py                  # Lambda entry point, pipeline orchestration
│   ├── config/settings.py          # Parameter Store config loader
│   ├── models/
│   │   ├── analysis.py             # Recommendation, AnalysisResult dataclasses
│   │   ├── exceptions.py           # Custom exception hierarchy
│   │   ├── resources.py            # ResourceItem, ResourceInventory
│   │   └── settings.py             # Settings dataclass
│   ├── prompts/analysis_prompt.py  # Bedrock Nova Lite prompt template
│   ├── services/
│   │   ├── analyzer.py             # Bedrock InvokeModel + JSON parsing
│   │   ├── notifier.py             # SES email + SNS fallback
│   │   ├── report_generator.py     # Jinja2 HTML rendering
│   │   ├── scanner.py              # Orchestrator (regions × scanners)
│   │   └── scanners/               # 11 per-service scanner modules
│   ├── templates/report.html       # HTML email template
│   └── utils/
│       ├── logger.py               # Structured JSON logging
│       └── retry.py                # Exponential backoff decorator
├── tests/
│   ├── unit/                       # pytest unit tests
│   ├── property/                   # Hypothesis property-based tests
│   └── conftest.py                 # Shared fixtures & strategies
├── template.yaml                   # AWS SAM infrastructure definition
├── requirements.txt                # Runtime dependencies
└── requirements-dev.txt            # Test dependencies
```

---

## ⚙️ Configuration

All configuration is stored in AWS Systems Manager Parameter Store under `/cost-guardian/`:

| Parameter | Description | Default |
|-----------|-------------|---------|
| `/cost-guardian/regions` | Comma-separated regions to scan | `us-east-1` |
| `/cost-guardian/recipient-emails` | Comma-separated recipient list | - |
| `/cost-guardian/sender-email` | Verified SES sender address | - |
| `/cost-guardian/sns-topic-arn` | SNS topic for failure alerts | (auto-created) |
| `/cost-guardian/s3-size-threshold-gb` | S3 bucket size threshold | `100` |
| `/cost-guardian/lambda-timeout-seconds` | Lambda timeout | `900` |

Change any parameter at runtime without redeploying:

```bash
aws ssm put-parameter --name /cost-guardian/regions \
  --value "us-east-1,us-west-2,eu-west-1" \
  --type String --overwrite
```

---

## 🔒 Security

- **Read-only IAM** — The Lambda role has only `Describe*`, `List*`, `Get*` permissions. It cannot modify, stop, or delete any resource.
- **No hardcoded secrets** — All configuration lives in Parameter Store.
- **Scoped permissions** — Each IAM statement is scoped to specific service actions, not `*`.
- **SNS publish restricted** — Limited to the specific alert topic ARN.
- **SSM access restricted** — Limited to the `/cost-guardian/*` parameter path.

---

## 🧪 Testing

```bash
# Install dev dependencies
pip install -r requirements-dev.txt

# Run unit tests
pytest tests/unit/ -v

# Run property-based tests (Hypothesis)
pytest tests/property/ -v

# Run all with coverage
pytest --cov=src --cov-report=term-missing
```

---

## 📧 Sample Report Output

The agent delivers an HTML email containing:

- **Executive Summary** — AI-generated overview of findings
- **Total Estimated Monthly Savings** — Dollar amount you could save
- **Top 5 Actions** — Highest-impact recommendations ranked by savings
- **Idle Resources** — Completely unused resources (zero traffic, stopped, no connections)
- **Underutilized Resources** — Resources that could be downsized
- **Per-recommendation details** — Resource ID, observation, recommendation, savings estimate, priority, risk level, and reasoning

---

## 🏛️ Design Principles

1. **Autonomous by default** — No dashboard, no CLI, no human trigger needed. The agent works while you sleep.
2. **Fault tolerant** — One failing AWS API doesn't kill the report. Failed services are skipped and logged.
3. **Fail loud** — If SES can't deliver, SNS alerts you. Failures are never silent.
4. **Deterministic where possible** — Cost math, thresholds, and orchestration are pure Python. Only natural language generation goes to Bedrock.
5. **Observable** — Structured JSON logs with correlation IDs, timeout warnings at 80%, full stack traces on errors.

---

## 🛠️ Built With

| Component | Technology |
|-----------|-----------|
| Runtime | Python 3.12, AWS Lambda (512 MB, 900s timeout) |
| AI | Amazon Bedrock, Nova Lite (`amazon.nova-lite-v1:0`) |
| Infrastructure | AWS SAM (CloudFormation) |
| Scheduling | Amazon EventBridge Scheduler |
| Configuration | AWS Systems Manager Parameter Store |
| Email | Amazon SES |
| Alerting | Amazon SNS |
| Monitoring | Amazon CloudWatch Logs (structured JSON, 30-day retention) |
| Testing | pytest, Hypothesis, moto |
| Development | [Kiro IDE](https://kiro.dev) — spec-driven development |

---

## 📝 How It Was Built

This project was built using **Kiro's spec-driven development** workflow:

1. **Requirements** — 10 formal requirements with SHALL/WHEN/IF/THEN acceptance criteria
2. **Design** — Typed interfaces, data models, 14 correctness properties, error hierarchy
3. **Tasks** — 15 top-level tasks with test checkpoints between phases
4. **Implementation** — Automated task execution with verification at each step

The full build log is in [`BUILD-LOG-AND-GUIDE.md`](./BUILD-LOG-AND-GUIDE.md).

---

## 🧹 Cleanup

To remove all deployed resources:

```bash
aws cloudformation delete-stack --stack-name CostGuardianStack
aws s3 rb s3://cost-guardian-deploy-$(aws sts get-caller-identity --query Account --output text) --force
```

---

## 📄 License

MIT

---

*Built for the AWS Builder Center Weekend Agent Challenge (July 2026)*
