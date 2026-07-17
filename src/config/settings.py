"""Config loader — retrieves application settings from AWS SSM Parameter Store."""

from __future__ import annotations

import boto3
from botocore.exceptions import ClientError

from src.models.exceptions import ConfigError
from src.models.settings import Settings

PARAMETER_PREFIX = "/cost-guardian/"

_PARAMETER_KEYS = [
    "regions",
    "recipient-emails",
    "sender-email",
    "sns-topic-arn",
    "s3-size-threshold-gb",
    "lambda-timeout-seconds",
]


def load_settings() -> Settings:
    """Load all configuration from AWS SSM Parameter Store.

    Reads parameters under the /cost-guardian/ prefix and returns a validated
    Settings instance.

    Raises:
        ConfigError: If any parameter is missing or cannot be parsed.
    """
    ssm = boto3.client("ssm")
    params: dict[str, str] = {}

    for key in _PARAMETER_KEYS:
        path = f"{PARAMETER_PREFIX}{key}"
        try:
            response = ssm.get_parameter(Name=path)
            params[key] = response["Parameter"]["Value"]
        except ClientError as exc:
            raise ConfigError(
                f"Failed to retrieve parameter '{path}': {exc}"
            ) from exc
        except (KeyError, TypeError) as exc:
            raise ConfigError(
                f"Malformed response for parameter '{path}': {exc}"
            ) from exc

    return _parse_settings(params)


def _parse_settings(params: dict[str, str]) -> Settings:
    """Parse raw parameter strings into a typed Settings instance.

    Raises:
        ConfigError: If any value cannot be parsed to the expected type.
    """
    try:
        regions = _parse_csv(params["regions"], "regions")
        recipient_emails = _parse_csv(params["recipient-emails"], "recipient-emails")
        sender_email = params["sender-email"].strip()
        if not sender_email:
            raise ConfigError("Parameter 'sender-email' must not be empty")
        sns_topic_arn = params["sns-topic-arn"].strip()
        if not sns_topic_arn:
            raise ConfigError("Parameter 'sns-topic-arn' must not be empty")
    except KeyError as exc:
        raise ConfigError(f"Missing parameter: {exc}") from exc

    try:
        s3_size_threshold_gb = float(params["s3-size-threshold-gb"])
    except (ValueError, KeyError) as exc:
        raise ConfigError(
            f"Parameter 's3-size-threshold-gb' must be a valid number: {exc}"
        ) from exc

    try:
        lambda_timeout_seconds = int(params["lambda-timeout-seconds"])
    except (ValueError, KeyError) as exc:
        raise ConfigError(
            f"Parameter 'lambda-timeout-seconds' must be a valid integer: {exc}"
        ) from exc

    return Settings(
        regions=regions,
        recipient_emails=recipient_emails,
        sender_email=sender_email,
        sns_topic_arn=sns_topic_arn,
        s3_size_threshold_gb=s3_size_threshold_gb,
        lambda_timeout_seconds=lambda_timeout_seconds,
    )


def _parse_csv(value: str, param_name: str) -> list[str]:
    """Parse a comma-separated string into a list of non-empty stripped values.

    Raises:
        ConfigError: If the result is an empty list.
    """
    items = [item.strip() for item in value.split(",") if item.strip()]
    if not items:
        raise ConfigError(
            f"Parameter '{param_name}' must contain at least one value"
        )
    return items
