"""Data model for application settings."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Settings:
    """Application configuration loaded from Parameter Store."""

    regions: list[str]
    recipient_emails: list[str]
    sender_email: str
    sns_topic_arn: str
    s3_size_threshold_gb: float
    lambda_timeout_seconds: int
