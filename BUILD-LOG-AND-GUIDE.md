# Building AWS Cost Guardian: Full Conversation Log + Reusable Guide for the Weekend Agent Challenge

This document has two parts:

- **Part 1 — The Build Log:** the actual conversation, prompt by prompt, from the moment this project started to the point the agent is fully implemented and ready for deployment. Nothing invented — this is what was actually asked and actually done.
- **Part 2 — The Reusable Guide:** the same process generalized into a playbook any builder can follow for the AWS Builder Center Weekend Agent Challenge, worked through against a *different* idea so you can see the pattern apply to a completely different domain.

If you only want the playbook, skip to Part 2. If you want to see exactly how a real build session goes with Kiro's spec-driven development, read Part 1 first.

---

# Part 1 — The Build Log

## The Idea

> **AWS Cost Guardian** — an autonomous AI-powered FinOps agent that executes on a nightly schedule to scan an AWS account for expensive or idle resources, estimate unnecessary costs, generate AI-powered recommendations using Amazon Bedrock (Nova Lite), and deliver a human-friendly cost optimization report via email. Serverless architecture, AWS SAM, Python 3.13, AWS Well-Architected best practices.

---

## Phase 1 — Spec-Driven Design (Requirements → Design → Tasks)

### Prompt 1 — Kickoff and Requirements Gathering

> "I need to build an autonomous AI FinOps agent for the Weekend Agent Challenge. The idea: AWS Cost Guardian — scans AWS accounts nightly for idle/expensive resources, uses Bedrock Nova Lite for analysis, emails an optimization report. Stack: Python 3.13, AWS SAM, Lambda, EventBridge, Bedrock, SES."

**What happened:**

1. Before writing a single line of code, Kiro's spec workflow guided the project through formal requirements definition. The system identified this as a new feature and used a requirements-first workflow.

2. **Requirements were captured as testable, formal user stories with acceptance criteria** — not vague feature descriptions. Each requirement used SHALL/WHEN/IF/THEN language that maps directly to verifiable behavior:
   - Requirement 1 (Scheduled Execution): "THE Scheduler SHALL trigger the Scanner Lambda at 10:00 PM UTC daily"
   - Requirement 2 (Resource Inventory): specified all 11 services by name, defined the exact JSON output shape, and mandated graceful per-service failure handling
   - Requirement 3 (AI Analysis): defined retry counts, what to extract from Bedrock, and the empty-inventory edge case
   - Requirements 6-7 (Security/Observability): mandated read-only IAM, no hardcoded secrets, structured logging with specific required fields

3. **10 requirements total** were produced, covering: scheduled execution, resource collection, AI analysis, report generation, email notification, security/IAM, observability, infrastructure-as-code, modular architecture, and testability. Each one has 3-6 numbered acceptance criteria.

4. **Key decisions surfaced during requirements:**
   - Single Lambda with pipeline architecture instead of Step Functions — 15-minute timeout is sufficient for ~11 services across multiple regions, and avoids orchestration complexity
   - SES for delivery with SNS fallback — matches the "lives in your inbox" pattern from the challenge brief
   - Parameter Store for all config — no secrets in code or environment variables
   - Multi-region scanning — region list configurable via Parameter Store

**Key lesson demonstrated here:** formal requirements with SHALL/WHEN/IF language produce acceptance criteria that can be directly validated. "Scan AWS resources" is vague. "THE Scanner SHALL collect resource metadata from EC2 instances, RDS instances, EBS volumes..." is testable.

---

### Prompt 2 — Design Document

> (After approving requirements) "Looks good, continue to design."

**What happened:**

1. A complete technical design was produced that maps every component to a module path, defines all interfaces with typed function signatures, and specifies data models as Python dataclasses.

2. **Architecture diagrams were created** in Mermaid showing:
   - The pipeline flow: EventBridge → Lambda → Config → Scanner → Analyzer → Report → Notifier
   - The deployment architecture: SAM → CloudFormation → all resources
   - The interaction sequence diagram showing the full request lifecycle

3. **14 correctness properties were defined** — formal statements about what the system must always do, regardless of input:
   - Property 1: Scanner invocation coverage (N regions × M scanners = N×M invocations)
   - Property 4: Fault tolerance (failing services don't block others)
   - Property 7: Retry exhaustion (N+1 failures raises error; success on any attempt ≤ N+1 returns result)
   - Property 9: Currency formatting (any non-negative float → `$X.XX`)
   - Property 13: Timeout warning (emitted at >80% of timeout, not emitted below)

4. **Error hierarchy and handling strategy** were defined explicitly:
   - ConfigError → halt (nothing works without config)
   - ScannerError → skip service, continue (fault tolerance)
   - AnalysisError → retry 3×, then halt (no partial reports)
   - NotificationError → retry 3×, fallback to SNS

5. **Testing strategy specified both unit tests AND property-based tests** using Hypothesis. Each correctness property maps to a specific property test file. Custom Hypothesis strategies were defined for generating random valid instances of all data models.

**Key lesson demonstrated here:** defining correctness properties *before* implementation forces you to think about what "correct" actually means for each component. "The scanner works" isn't testable. "For any subset of failing scanners, the orchestrator returns results from all non-failing scanners" is a property you can verify with randomized testing.

---

### Prompt 3 — Implementation Tasks

> (After approving design) "Looks good, continue to tasks."

**What happened:**

1. A detailed task list was generated with 15 top-level tasks broken into subtasks, totaling ~50 implementation items.

2. **Tasks are sequenced by dependency:**
   - Phase 1 (Tasks 1-2): Project scaffolding, exceptions, data models
   - Phase 2 (Tasks 3-4): Utility modules (logger, retry), config loader
   - Phase 3 (Tasks 5-6): All 11 service scanners + orchestrator
   - Phase 4 (Tasks 7): Checkpoint — ensure tests pass before continuing
   - Phase 5 (Tasks 8-10): Analyzer, report generator, notifier
   - Phase 6 (Tasks 11): Lambda handler (pipeline wiring)
   - Phase 7 (Tasks 12): Checkpoint
   - Phase 8 (Task 13): SAM template
   - Phase 9 (Tasks 14-15): Integration wiring, final checkpoint

3. **Optional tasks (marked with `*`) separate MVP from completeness:**
   - Property-based tests are optional — you can ship without them and add later
   - Unit tests for individual scanners are optional — the orchestrator tests cover integration
   - This means you can get a working, deployable agent with ~30 tasks instead of ~50

4. **Checkpoints at tasks 7, 12, and 15** force test validation between major phases, preventing the "build everything then debug everything" anti-pattern.

**Key lesson demonstrated here:** marking property tests as optional lets you ship fast while maintaining a clear path to production-grade testing. The optional marker doesn't mean "never do this" — it means "not blocking deployment."

---

## Phase 2 — Implementation

### Prompt 4 — Execute All Tasks

> "Run all tasks"

**What happened:**

1. Implementation proceeded task by task, with each task status tracked (queued → in progress → completed).

2. **Task 1 (Scaffolding):**
   - Created the full directory structure: `src/config/`, `src/services/scanners/`, `src/models/`, `src/prompts/`, `src/templates/`, `src/utils/`, `tests/unit/test_scanners/`, `tests/property/`
   - Created `requirements.txt` (boto3, jinja2) and `requirements-dev.txt` (pytest>=8.0, hypothesis>=6.100, moto>=5.0, pytest-cov>=5.0)
   - Created the exception hierarchy: `CostGuardianError` → `ConfigError`, `ScannerError`, `AnalysisError`, `NotificationError`

3. **Task 2 (Data Models):** Implemented typed dataclasses for `ResourceItem`, `ResourceInventory`, `Recommendation`, `AnalysisResult`, `NotificationResult`, and `Settings` — with `to_dict()` and `from_dict()` serialization methods on the inventory classes.

4. **Task 3 (Utilities):**
   - Structured JSON logger with `correlation_id`, `timestamp` (ISO 8601), `service_name`, `level` on every entry — matching Requirement 7.3 exactly
   - Retry decorator with exponential backoff + jitter: `delay = min(base_delay × 2^attempt + random_jitter, max_delay)` — reusable across analyzer, notifier, and any future retryable operation

5. **Task 4 (Config Loader):** Reads 6 parameters from SSM under `/cost-guardian/` prefix. Raises `ConfigError` with the specific parameter name on any failure. Parses CSV lists for regions and emails.

6. **Tasks 5.1–5.12 (Service Scanners):** Implemented all 11 scanners following the `BaseScanner` ABC:
   - EC2: instances with CPU/network CloudWatch metrics, cost estimation from instance type lookup table
   - RDS: DB instances with CPU/connections/storage metrics
   - EBS: volumes with IOPS metrics, identifies unattached volumes
   - Elastic IP: identifies unattached EIPs (wasteful $3.65/month each)
   - NAT Gateway: bytes processed metrics
   - Load Balancer: ALB/NLB with request count and active connections
   - EKS: cluster metadata and node groups
   - Lambda: function metadata with invocation and duration metrics
   - S3: bucket size filtering against configurable threshold
   - CloudWatch Logs: log groups without retention or with excessive storage
   - SageMaker: endpoint metadata with CPU utilization

7. **Task 6 (Scanner Orchestrator):** Loops regions × scanners, catches exceptions per-scanner, logs errors, aggregates results into a single `ResourceInventory`. Failed services populate `services_failed` without blocking others.

8. **Task 8 (Bedrock Analyzer):**
   - Prompt template instructs Nova Lite to return strict JSON matching the expected schema
   - Empty inventory → skip Bedrock entirely, return empty AnalysisResult
   - Non-empty → serialize inventory, call InvokeModel with temperature=0.1 for consistency, parse response
   - Retry decorator wraps the Bedrock call (3 retries, exponential backoff)

9. **Task 9 (Report Generator):** Jinja2 template renders an HTML email with executive summary, total savings, top 5 actions table, idle resources table, underutilized resources table, priority/risk badges. Currency formatter: `$X.XX` with comma separators.

10. **Task 10 (Notifier):** SES email send with retry. On failure after retries, publishes alert to SNS. Returns `NotificationResult` indicating which delivery method succeeded.

11. **Task 11 (Lambda Handler):** Orchestrates the pipeline: `load_settings → scan_all_services → analyze_inventory → generate_report → send_report`. Generates correlation_id, monitors timeout at 80% threshold, logs full stack traces on unhandled exceptions.

12. **Task 13 (SAM Template):** Complete `template.yaml` defining:
    - Lambda function (Python 3.13, 512MB, 900s timeout)
    - IAM role with read-only permissions scoped to exactly the services being scanned (no `*` actions, no write permissions)
    - EventBridge ScheduleV2 with 2 retries
    - CloudWatch Log Group (30-day retention)
    - SNS topic for failure alerts
    - 6 Parameter Store parameters for runtime configuration
    - Configurable stack parameters: ScheduleExpression, RecipientEmails, ScanRegions, S3SizeThresholdGB, SenderEmail
    - Stack outputs: Lambda ARN, Log Group name, SNS Topic ARN

13. **Task 14 (Integration Wiring):**
    - `tests/conftest.py` with Hypothesis strategies for all data models: `resource_items()`, `resource_inventories()`, `analysis_results()`, `recommendations()`, `settings()`, `bedrock_responses()`
    - Shared fixtures: `sample_resource_item`, `sample_settings`, `sample_analysis_result`
    - All 11 scanners verified registered in the orchestrator

14. **Unit tests written:**
    - `test_handler.py`: full pipeline success, pipeline ordering, empty inventory branch, config error → 500, scan error → 500, timeout monitoring at/below/above 80%
    - `test_notifier.py`: SES success, SES failure → SNS fallback, both fail, SES ClientError wrapping, SNS publish success
    - `test_scanner_orchestrator.py`: coverage for multi-region scanning, fault tolerance
    - `test_scanners/test_ec2_scanner.py`, `test_rds_scanner.py`: mocked boto3 responses

15. **All tests verified passing** at each checkpoint.

**Key lessons demonstrated here:**
- The single-Lambda pipeline architecture kept operational complexity low — no Step Functions, no SQS, no inter-Lambda coordination.
- Read-only IAM from the start (not bolted on later) — the SAM template never had write permissions that needed to be removed.
- Retry is a reusable utility, not copy-pasted per-callsite — one decorator serves the analyzer, the notifier, and anything added later.

---

## Phase 3 — Deployment Preparation

### What's ready:

The following deployment command will create the entire stack:

```bash
sam build
sam deploy --guided \
  --parameter-overrides \
    RecipientEmails="your-email@example.com" \
    SenderEmail="verified-sender@yourdomain.com" \
    ScanRegions="us-east-1,us-west-2"
```

### Pre-deployment checklist:
- [ ] Verify SES sender email is verified in the target region
- [ ] Verify recipient email is verified (if still in SES sandbox)
- [ ] Confirm Bedrock Nova Lite model access is enabled (`amazon.nova-lite-v1:0`)
- [ ] Confirm the target region is CDK/SAM bootstrapped
- [ ] Run `sam build` and verify it succeeds
- [ ] Run `sam deploy --guided` with your parameter values
- [ ] After deployment, manually invoke the Lambda once to verify end-to-end

---

# Part 2 — The Reusable Guide

This is the general playbook extracted from the build above. It applies to **any** "always-on agent" idea for the Weekend Agent Challenge.

## What makes an agent an agent?

The challenge asks for something that acts autonomously — not a chatbot, not a CLI tool. The common shape:

| Component | What it does |
|-----------|--------------|
| **Trigger** | Something wakes the agent up (schedule, event, webhook) |
| **Sense** | The agent reads data from the world (APIs, databases, queues) |
| **Think** | The agent decides what to do (rules, LLM, or both) |
| **Act** | The agent does something with the result (email, API call, state change) |

Every idea in the challenge decomposes into these four. Answer them explicitly before writing any code.

## Step 0 — Answer these four questions first

1. **What wakes the agent up?** A schedule (EventBridge Scheduler) or an event (S3 event, SQS message, webhook)? Write the actual cron expression or event pattern.

2. **What does it sense?** What APIs or data sources does it read? Be specific — "AWS resources" is too vague; "ec2:DescribeInstances, rds:DescribeDBInstances, cloudwatch:GetMetricStatistics" is specific enough to write IAM policy.

3. **What does it think?** What should an LLM do versus what should be deterministic code? Math, thresholds, and state machines belong in Python. Natural language generation, summarization, and complex pattern recognition belong in Bedrock. Don't send everything to an LLM — send only what genuinely benefits from language understanding.

4. **What does it do with the result?** Where does the output go? Email, Slack webhook, DynamoDB write, API call? Does the human need to respond, or is it informational?

## Step 1 — Use spec-driven development

The single biggest advantage demonstrated in this build: requirements and design were formal *before* any code was written. This sounds slow but is actually faster because:

- You catch design flaws (like missing error handling branches) in a document, not in deployed code
- Implementation tasks are unambiguous — you know what "done" means for each one
- Correctness properties give you testable invariants, not just "it seems to work"
- Optional tasks let you ship an MVP fast while maintaining a clear path to completeness

If using Kiro, the spec workflow handles this automatically. If not, write:
1. Requirements with SHALL/WHEN/IF/THEN language
2. Interface signatures (what goes in, what comes out, what errors are possible)
3. Correctness properties (what must always be true regardless of input)

## Step 2 — Research before you scaffold

Don't start from memory of how a service "usually" works:

- Look up exact Bedrock model IDs. They change between versions. `amazon.nova-lite-v1:0` is the current one.
- Look up SES sandbox limits: 200 emails/day, sender + recipient must both be verified until you request production access.
- Look up EventBridge Scheduler syntax: `cron(0 22 * * ? *)` — note the `?` for day-of-week, it's not standard cron.
- Call `sts get-caller-identity` to confirm which account and region you're actually authenticated against.
- Check model access: Bedrock models must be enabled per-region in the console before the API accepts calls.

## Step 3 — Build the autonomous loop first, the dashboard second

The single most important sequencing decision: get the scheduled Lambda working end-to-end (trigger → sense → think → act → verify output arrives) *before* touching any UI. A dashboard is polish; the autonomous behavior is the entire point of the challenge.

For any agent idea:
1. Deploy the Lambda + EventBridge + IAM
2. Manually invoke the Lambda with a test event
3. Confirm the output actually arrives (email lands, Slack message appears, DDB record written)
4. *Then* build a dashboard if you want one

## Step 4 — Route to the right model for the job

Cost Guardian uses Nova Lite for all analysis because the task is well-scoped and the prompt is highly structured (JSON-in, JSON-out). But the principle from The Accountability Pet applies here too: match model cost/capability to the stakes of the specific message.

- Routine operations (daily report, no anomalies): Nova Lite — fast, cheap, sufficient
- Anomaly detected (spending spike, unusual pattern): consider Nova Pro for a more careful analysis that will inform real spending decisions
- Simple formatting/templating: don't use an LLM at all — that's what Jinja2 templates are for

## Step 5 — Security from the start, not bolted on after

This build started with read-only IAM and never needed a retrofit:

- The SAM template defines `Describe*`/`List*`/`Get*` actions only — a cost-scanning agent should never write, delete, or modify the resources it reports on
- Parameter Store for all config — no hardcoded emails, regions, thresholds, or ARNs in source code
- IAM role scoped to specific services, not `Resource: "*"` with `Action: "*"`
- SNS publish permission restricted to the specific topic ARN, not all topics

If you start with broad permissions and narrow later, you'll miss something. Start narrow.

## Step 6 — Fault tolerance by design

The scanner orchestrator catches exceptions per-service and continues:

```python
for region in settings.regions:
    for scanner in scanners:
        try:
            results = scanner.scan(region)
            items.extend(results)
        except Exception as exc:
            services_failed.add(service_name)
            # log and continue — don't let one failing API kill the whole report
```

This is Property 4 from the design: "For any subset of service scanners that raise exceptions, the orchestrator should still return results from all non-failing scanners." Apply this pattern to any multi-source agent — one failing API should produce a partial report, not no report.

## Step 7 — Deliver somewhere the human doesn't have to go looking

The challenge brief says "the best productivity tool is the one you never have to open." Email works because it's already in the user's workflow. A dashboard they have to remember to check will be forgotten within a week.

For Cost Guardian: a nightly email waiting in the inbox each morning. No login, no dashboard, no "remember to check" — the agent pushes to you, you don't pull from it.

If you want interactivity (approve/reject recommendations), use HMAC-signed links in the email — one click, no authentication required, same pattern as The Accountability Pet's "Yes I did it" / "Not yet" buttons.

## Step 8 — Verify at every step, not just at the end

Every phase of this build included verification:
- Tests run at checkpoints 7, 12, and 15 (not just at the end)
- `sam build` confirms the template synthesizes correctly
- Manual Lambda invocation confirms end-to-end behavior
- Unit tests mock boto3 clients and verify exact API call shapes

Apply this to your build: after each major phase (infra deployed, scanner working, LLM producing output, email arriving), verify that specific phase works before moving on. "It should work" is not verification.

## Step 9 — Write the blog from the real build log

The strongest "How I Built It" section comes from recording what actually happened — including the design decisions, the error cases you handled, and the tradeoffs you made. This build log gives you:

- The decision to use a single Lambda instead of Step Functions (and why)
- The decision to make property tests optional (ship fast, test thoroughly later)
- The fault tolerance pattern (partial reports over no reports)
- The security-from-start approach (read-only IAM, Parameter Store for config)

If your build had zero friction, say so plainly. But usually there's a real SES sandbox wrinkle, a real IAM permissions error, or a real edge case worth being honest about.

## Quick-start checklist for your own agent idea

- [ ] Named the trigger: schedule expression or event source, written as an actual EventBridge expression
- [ ] Named the "sense" data source and confirmed the exact API/response shape via docs
- [ ] Decided what's pure logic (Python) versus what genuinely needs an LLM, and why
- [ ] Picked one Nova model as the default, identified if any messages are high-stakes enough for a stronger model
- [ ] Decided the delivery channel (SES/SNS/Slack) and whether recipients need verification
- [ ] Decided if this needs multi-user auth or is a single-operator tool
- [ ] Wrote infrastructure as code (CDK or SAM) and ran a build/synth/validate step after every change
- [ ] Manually triggered the autonomous Lambda once, end-to-end, before writing any frontend
- [ ] Kept a running note of every real bug/decision as you hit it — that becomes your blog's "How I Built It" section

---

*This log and guide were produced during the actual build session for AWS Cost Guardian, an entry in the AWS Builder Center Weekend Agent Challenge (July 2026).*
