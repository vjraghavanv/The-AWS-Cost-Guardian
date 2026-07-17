"""Unit tests for the config loader module."""

import boto3
import pytest
from moto import mock_aws

from src.config.settings import load_settings
from src.models.exceptions import ConfigError
from src.models.settings import Settings

PARAMETER_PREFIX = "/cost-guardian/"


def _put_all_parameters(ssm_client: object) -> None:
    """Helper to put all required parameters into mocked SSM."""
    params = {
        "regions": "us-east-1,us-west-2",
        "recipient-emails": "alice@example.com,bob@example.com",
        "sender-email": "noreply@example.com",
        "sns-topic-arn": "arn:aws:sns:us-east-1:123456789012:alerts",
        "s3-size-threshold-gb": "50.0",
        "lambda-timeout-seconds": "900",
    }
    for key, value in params.items():
        ssm_client.put_parameter(
            Name=f"{PARAMETER_PREFIX}{key}",
            Value=value,
            Type="String",
        )


@mock_aws
def test_load_settings_success() -> None:
    """Successful loading returns a properly populated Settings instance."""
    ssm = boto3.client("ssm", region_name="us-east-1")
    _put_all_parameters(ssm)

    settings = load_settings()

    assert isinstance(settings, Settings)
    assert settings.regions == ["us-east-1", "us-west-2"]
    assert settings.recipient_emails == ["alice@example.com", "bob@example.com"]
    assert settings.sender_email == "noreply@example.com"
    assert settings.sns_topic_arn == "arn:aws:sns:us-east-1:123456789012:alerts"
    assert settings.s3_size_threshold_gb == 50.0
    assert settings.lambda_timeout_seconds == 900


@mock_aws
def test_load_settings_missing_parameter() -> None:
    """Missing parameter raises ConfigError."""
    ssm = boto3.client("ssm", region_name="us-east-1")
    # Only put some parameters, omitting 'regions'
    ssm.put_parameter(
        Name=f"{PARAMETER_PREFIX}recipient-emails",
        Value="test@example.com",
        Type="String",
    )

    with pytest.raises(ConfigError, match="Failed to retrieve parameter"):
        load_settings()


@mock_aws
def test_load_settings_malformed_float() -> None:
    """Malformed float value raises ConfigError."""
    ssm = boto3.client("ssm", region_name="us-east-1")
    _put_all_parameters(ssm)
    # Overwrite with bad value
    ssm.put_parameter(
        Name=f"{PARAMETER_PREFIX}s3-size-threshold-gb",
        Value="not-a-number",
        Type="String",
        Overwrite=True,
    )

    with pytest.raises(ConfigError, match="must be a valid number"):
        load_settings()


@mock_aws
def test_load_settings_malformed_int() -> None:
    """Malformed integer value raises ConfigError."""
    ssm = boto3.client("ssm", region_name="us-east-1")
    _put_all_parameters(ssm)
    # Overwrite with bad value
    ssm.put_parameter(
        Name=f"{PARAMETER_PREFIX}lambda-timeout-seconds",
        Value="12.5",
        Type="String",
        Overwrite=True,
    )

    with pytest.raises(ConfigError, match="must be a valid integer"):
        load_settings()


@mock_aws
def test_load_settings_empty_csv() -> None:
    """Empty comma-separated values raise ConfigError."""
    ssm = boto3.client("ssm", region_name="us-east-1")
    _put_all_parameters(ssm)
    # Overwrite regions with empty/whitespace-only
    ssm.put_parameter(
        Name=f"{PARAMETER_PREFIX}regions",
        Value="  ,  , ",
        Type="String",
        Overwrite=True,
    )

    with pytest.raises(ConfigError, match="must contain at least one value"):
        load_settings()


@mock_aws
def test_load_settings_empty_sender_email() -> None:
    """Empty sender email raises ConfigError."""
    ssm = boto3.client("ssm", region_name="us-east-1")
    _put_all_parameters(ssm)
    ssm.put_parameter(
        Name=f"{PARAMETER_PREFIX}sender-email",
        Value="   ",
        Type="String",
        Overwrite=True,
    )

    with pytest.raises(ConfigError, match="must not be empty"):
        load_settings()
