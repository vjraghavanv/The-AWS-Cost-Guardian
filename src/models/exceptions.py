"""Custom exception hierarchy for AWS Cost Guardian."""


class CostGuardianError(Exception):
    """Base exception for all Cost Guardian errors."""

    pass


class ConfigError(CostGuardianError):
    """Failed to load configuration from Parameter Store."""

    pass


class ScannerError(CostGuardianError):
    """Error during resource scanning (per-service, non-fatal)."""

    def __init__(self, message: str, service: str, region: str) -> None:
        super().__init__(message)
        self.service = service
        self.region = region


class AnalysisError(CostGuardianError):
    """Bedrock API failure after all retries exhausted."""

    pass


class NotificationError(CostGuardianError):
    """SES delivery failure after all retries (before SNS fallback)."""

    pass
