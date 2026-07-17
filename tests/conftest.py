"""Shared pytest fixtures and Hypothesis strategies for AWS Cost Guardian tests."""

from __future__ import annotations

import string

import hypothesis.strategies as st
from hypothesis import settings as hypothesis_settings

from src.models.analysis import AnalysisResult, NotificationResult, Recommendation
from src.models.resources import ResourceInventory, ResourceItem
from src.models.settings import Settings

# Set default Hypothesis profile
hypothesis_settings.register_profile("default", max_examples=100)
hypothesis_settings.load_profile("default")


# --- Hypothesis Strategies ---

SERVICES = [
    "EC2",
    "RDS",
    "EBS",
    "ElasticIP",
    "NATGateway",
    "ELB",
    "EKS",
    "Lambda",
    "S3",
    "CloudWatchLogs",
    "SageMaker",
]

REGIONS = ["us-east-1", "us-west-2", "eu-west-1", "ap-southeast-1"]

STATES = ["running", "stopped", "available", "in-use", "active", "InService"]


@st.composite
def resource_items(draw: st.DrawFn) -> ResourceItem:
    """Generate random valid ResourceItem instances."""
    resource_id = draw(
        st.text(alphabet=string.ascii_letters, min_size=5, max_size=30)
    )
    service = draw(st.sampled_from(SERVICES))
    resource_type = draw(st.text(min_size=3, max_size=20))
    region = draw(st.sampled_from(REGIONS))
    state = draw(st.sampled_from(STATES))
    utilization_metrics = draw(
        st.dictionaries(
            keys=st.text(
                min_size=3,
                max_size=20,
                alphabet=string.ascii_lowercase + "_",
            ),
            values=st.floats(
                min_value=0, max_value=100, allow_nan=False, allow_infinity=False
            ),
            min_size=0,
            max_size=5,
        )
    )
    estimated_monthly_cost = draw(
        st.floats(
            min_value=0, max_value=10000, allow_nan=False, allow_infinity=False
        )
    )
    tags = draw(
        st.dictionaries(
            keys=st.text(min_size=1, max_size=10),
            values=st.text(min_size=1, max_size=20),
            max_size=5,
        )
    )
    created_at = draw(st.one_of(st.none(), st.just("2024-01-01T00:00:00+00:00")))
    last_activity = draw(
        st.one_of(st.none(), st.just("2024-01-15T12:00:00+00:00"))
    )

    return ResourceItem(
        resource_id=resource_id,
        service=service,
        resource_type=resource_type,
        region=region,
        state=state,
        utilization_metrics=utilization_metrics,
        estimated_monthly_cost=estimated_monthly_cost,
        tags=tags,
        created_at=created_at,
        last_activity=last_activity,
    )


@st.composite
def resource_inventories(
    draw: st.DrawFn, min_items: int = 0, max_items: int = 50
) -> ResourceInventory:
    """Generate random valid ResourceInventory instances."""
    items = draw(
        st.lists(resource_items(), min_size=min_items, max_size=max_items)
    )
    regions_scanned = draw(
        st.lists(st.sampled_from(REGIONS), min_size=1, max_size=4)
    )
    services_scanned = draw(
        st.lists(st.sampled_from(SERVICES), min_size=0, max_size=11)
    )
    services_failed = draw(
        st.lists(st.sampled_from(SERVICES), min_size=0, max_size=3)
    )
    total_estimated_monthly_cost = sum(
        item.estimated_monthly_cost for item in items
    )

    return ResourceInventory(
        scan_timestamp="2024-01-01T22:00:00+00:00",
        regions_scanned=regions_scanned,
        services_scanned=services_scanned,
        services_failed=services_failed,
        items=items,
        total_estimated_monthly_cost=total_estimated_monthly_cost,
    )


@st.composite
def recommendations(draw: st.DrawFn) -> Recommendation:
    """Generate random valid Recommendation instances."""
    resource_id = draw(
        st.text(alphabet=string.ascii_letters, min_size=5, max_size=30)
    )
    service = draw(st.sampled_from(SERVICES))
    observation = draw(st.text(min_size=5, max_size=100))
    recommendation = draw(st.text(min_size=5, max_size=100))
    estimated_monthly_savings = draw(
        st.floats(
            min_value=0, max_value=1000, allow_nan=False, allow_infinity=False
        )
    )
    priority = draw(st.sampled_from(["High", "Medium", "Low"]))
    risk = draw(st.sampled_from(["Low", "Medium", "High"]))
    reason = draw(st.text(min_size=5, max_size=100))

    return Recommendation(
        resource_id=resource_id,
        service=service,
        observation=observation,
        recommendation=recommendation,
        estimated_monthly_savings=estimated_monthly_savings,
        priority=priority,
        risk=risk,
        reason=reason,
    )


@st.composite
def analysis_results(draw: st.DrawFn) -> AnalysisResult:
    """Generate random valid AnalysisResult instances."""
    idle_resources = draw(st.lists(recommendations(), min_size=0, max_size=5))
    underutilized_resources = draw(
        st.lists(recommendations(), min_size=0, max_size=5)
    )
    all_recs = idle_resources + underutilized_resources
    top_actions = all_recs[:5]
    total_savings = sum(r.estimated_monthly_savings for r in all_recs)
    summary = draw(st.text(min_size=10, max_size=200))

    return AnalysisResult(
        scan_timestamp="2024-01-01T22:00:00+00:00",
        total_estimated_monthly_savings=total_savings,
        idle_resources=idle_resources,
        underutilized_resources=underutilized_resources,
        top_actions=top_actions,
        all_recommendations=all_recs,
        summary=summary,
    )


@st.composite
def settings(draw: st.DrawFn) -> Settings:
    """Generate random valid Settings instances."""
    regions = draw(
        st.lists(st.sampled_from(REGIONS), min_size=1, max_size=4, unique=True)
    )
    num_recipients = draw(st.integers(min_value=1, max_value=5))
    recipient_emails = [
        f"user{i}@example.com" for i in range(num_recipients)
    ]
    sender_email = draw(
        st.just("noreply@example.com")
    )
    sns_topic_arn = draw(
        st.just("arn:aws:sns:us-east-1:123456789012:cost-guardian-alerts")
    )
    s3_size_threshold_gb = draw(
        st.floats(min_value=0.1, max_value=1000.0, allow_nan=False, allow_infinity=False)
    )
    lambda_timeout_seconds = draw(
        st.integers(min_value=60, max_value=900)
    )

    return Settings(
        regions=regions,
        recipient_emails=recipient_emails,
        sender_email=sender_email,
        sns_topic_arn=sns_topic_arn,
        s3_size_threshold_gb=s3_size_threshold_gb,
        lambda_timeout_seconds=lambda_timeout_seconds,
    )


@st.composite
def bedrock_responses(draw: st.DrawFn) -> dict:
    """Generate valid JSON dicts matching the expected Bedrock response schema."""
    num_idle = draw(st.integers(min_value=0, max_value=3))
    num_underutilized = draw(st.integers(min_value=0, max_value=3))

    def make_recommendation() -> dict:
        return {
            "resource_id": draw(
                st.text(alphabet=string.ascii_letters, min_size=5, max_size=20)
            ),
            "service": draw(st.sampled_from(SERVICES)),
            "observation": draw(st.text(min_size=5, max_size=80)),
            "recommendation": draw(st.text(min_size=5, max_size=80)),
            "estimated_monthly_savings": round(
                draw(
                    st.floats(
                        min_value=0,
                        max_value=500,
                        allow_nan=False,
                        allow_infinity=False,
                    )
                ),
                2,
            ),
            "priority": draw(st.sampled_from(["High", "Medium", "Low"])),
            "risk": draw(st.sampled_from(["Low", "Medium", "High"])),
            "reason": draw(st.text(min_size=5, max_size=80)),
        }

    idle_resources = [make_recommendation() for _ in range(num_idle)]
    underutilized_resources = [
        make_recommendation() for _ in range(num_underutilized)
    ]
    all_recs = idle_resources + underutilized_resources

    return {
        "idle_resources": idle_resources,
        "underutilized_resources": underutilized_resources,
        "top_actions": all_recs[:5],
        "all_recommendations": all_recs,
        "total_estimated_monthly_savings": round(
            sum(r["estimated_monthly_savings"] for r in all_recs), 2
        ),
        "summary": draw(st.text(min_size=10, max_size=200)),
    }



# --- Shared Pytest Fixtures ---

import pytest


@pytest.fixture
def sample_resource_item() -> ResourceItem:
    """A fixed ResourceItem instance for unit tests."""
    return ResourceItem(
        resource_id="i-0123456789abcdef0",
        service="EC2",
        resource_type="t3.medium",
        region="us-east-1",
        state="running",
        utilization_metrics={"cpu_avg": 2.3, "network_in": 0.1},
        estimated_monthly_cost=30.37,
        tags={"Name": "test-instance", "Environment": "dev"},
        created_at="2024-01-01T00:00:00+00:00",
        last_activity="2024-01-15T12:00:00+00:00",
    )


@pytest.fixture
def sample_settings() -> Settings:
    """A fixed Settings instance for unit tests."""
    return Settings(
        regions=["us-east-1", "us-west-2"],
        recipient_emails=["admin@example.com", "ops@example.com"],
        sender_email="noreply@example.com",
        sns_topic_arn="arn:aws:sns:us-east-1:123456789012:cost-guardian-alerts",
        s3_size_threshold_gb=50.0,
        lambda_timeout_seconds=900,
    )


@pytest.fixture
def sample_analysis_result() -> AnalysisResult:
    """A fixed AnalysisResult instance for unit tests."""
    idle_rec = Recommendation(
        resource_id="i-idle123",
        service="EC2",
        observation="Instance has 0% CPU utilization for 14 days",
        recommendation="Stop or terminate this instance",
        estimated_monthly_savings=45.00,
        priority="High",
        risk="Low",
        reason="No activity detected in the last 14 days",
    )
    underutilized_rec = Recommendation(
        resource_id="i-under456",
        service="RDS",
        observation="Database connections average 0.5 per day",
        recommendation="Consider downsizing or using Aurora Serverless",
        estimated_monthly_savings=120.50,
        priority="Medium",
        risk="Medium",
        reason="Very low connection count suggests oversized instance",
    )
    all_recs = [idle_rec, underutilized_rec]
    return AnalysisResult(
        scan_timestamp="2024-01-01T22:00:00+00:00",
        total_estimated_monthly_savings=165.50,
        idle_resources=[idle_rec],
        underutilized_resources=[underutilized_rec],
        top_actions=all_recs,
        all_recommendations=all_recs,
        summary="Found 2 optimization opportunities totaling $165.50/month in potential savings.",
    )
