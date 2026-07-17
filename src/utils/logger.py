"""Structured JSON logging for AWS Cost Guardian Lambda."""

import json
import logging
import sys
from datetime import datetime, timezone


class JsonFormatter(logging.Formatter):
    """Custom formatter that outputs structured JSON log entries for CloudWatch."""

    def __init__(self, correlation_id: str, service_name: str) -> None:
        super().__init__()
        self.correlation_id = correlation_id
        self.service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            "correlation_id": self.correlation_id,
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
            "service_name": self.service_name,
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
        }

        if record.exc_info and record.exc_info[0] is not None:
            log_entry["exception"] = self.formatException(record.exc_info)

        if hasattr(record, "extra_fields") and record.extra_fields:
            log_entry.update(record.extra_fields)

        return json.dumps(log_entry, default=str)


def get_logger(correlation_id: str, service_name: str) -> logging.Logger:
    """Factory function that returns a configured logger with structured JSON output.

    Args:
        correlation_id: Unique identifier for correlating log entries across a single execution.
        service_name: Name of the service or component emitting the log.

    Returns:
        A configured logging.Logger instance that outputs JSON to stdout.
    """
    logger_name = f"cost_guardian.{service_name}.{correlation_id}"
    logger = logging.getLogger(logger_name)

    # Avoid adding duplicate handlers if get_logger is called multiple times
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        formatter = JsonFormatter(correlation_id=correlation_id, service_name=service_name)
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.DEBUG)
        # Prevent propagation to root logger to avoid duplicate output
        logger.propagate = False

    return logger
