"""Data models for cost analysis results and notifications."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Recommendation:
    """A single cost optimization recommendation."""

    resource_id: str
    service: str
    observation: str  # Plain English description of finding
    recommendation: str  # Suggested action
    estimated_monthly_savings: float
    priority: str  # "High", "Medium", "Low"
    risk: str  # "Low", "Medium", "High" — risk of taking the action
    reason: str  # Why this is recommended


@dataclass
class AnalysisResult:
    """Complete analysis output from Bedrock Nova Lite."""

    scan_timestamp: str
    total_estimated_monthly_savings: float
    idle_resources: list[Recommendation]
    underutilized_resources: list[Recommendation]
    top_actions: list[Recommendation]  # Top 5 by savings
    all_recommendations: list[Recommendation]
    summary: str  # AI-generated executive summary


@dataclass
class NotificationResult:
    """Result of sending the cost report notification."""

    success: bool
    delivery_method: str  # "ses" or "sns_fallback"
    message_id: str | None
    error: str | None
