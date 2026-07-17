"""Unit tests for structured JSON logger."""

import json
import logging
from io import StringIO
from unittest.mock import patch

from src.utils.logger import JsonFormatter, get_logger


class TestGetLogger:
    """Tests for the get_logger factory function."""

    def test_returns_logger_instance(self):
        logger = get_logger("corr-123", "test-service")
        assert isinstance(logger, logging.Logger)

    def test_logger_has_handler(self):
        logger = get_logger("corr-456", "scanner")
        assert len(logger.handlers) >= 1

    def test_logger_level_is_debug(self):
        logger = get_logger("corr-789", "analyzer")
        assert logger.level == logging.DEBUG

    def test_no_duplicate_handlers_on_repeated_calls(self):
        logger1 = get_logger("corr-dup", "service-a")
        handler_count = len(logger1.handlers)
        logger2 = get_logger("corr-dup", "service-a")
        assert logger1 is logger2
        assert len(logger2.handlers) == handler_count

    def test_does_not_propagate(self):
        logger = get_logger("corr-prop", "notifier")
        assert logger.propagate is False


class TestJsonFormatter:
    """Tests for JSON-formatted log output."""

    def _capture_log_output(self, correlation_id: str, service_name: str) -> tuple[logging.Logger, StringIO]:
        """Helper to capture log output to a string buffer."""
        logger_name = f"test_capture.{correlation_id}.{service_name}"
        logger = logging.getLogger(logger_name)
        logger.handlers.clear()

        stream = StringIO()
        handler = logging.StreamHandler(stream)
        formatter = JsonFormatter(correlation_id=correlation_id, service_name=service_name)
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.DEBUG)
        logger.propagate = False
        return logger, stream

    def test_output_is_valid_json(self):
        logger, stream = self._capture_log_output("corr-json", "test")
        logger.info("hello world")
        output = stream.getvalue().strip()
        parsed = json.loads(output)
        assert isinstance(parsed, dict)

    def test_contains_correlation_id(self):
        logger, stream = self._capture_log_output("abc-123", "svc")
        logger.info("test message")
        parsed = json.loads(stream.getvalue().strip())
        assert parsed["correlation_id"] == "abc-123"

    def test_contains_service_name(self):
        logger, stream = self._capture_log_output("corr-1", "my-scanner")
        logger.info("scanning")
        parsed = json.loads(stream.getvalue().strip())
        assert parsed["service_name"] == "my-scanner"

    def test_contains_iso8601_timestamp(self):
        logger, stream = self._capture_log_output("corr-ts", "svc")
        logger.info("time check")
        parsed = json.loads(stream.getvalue().strip())
        ts = parsed["timestamp"]
        # ISO 8601 format: YYYY-MM-DDTHH:MM:SS.ffffffZ
        assert "T" in ts
        assert ts.endswith("Z")

    def test_contains_level_info(self):
        logger, stream = self._capture_log_output("corr-lvl", "svc")
        logger.info("info msg")
        parsed = json.loads(stream.getvalue().strip())
        assert parsed["level"] == "INFO"

    def test_contains_level_warning(self):
        logger, stream = self._capture_log_output("corr-warn", "svc")
        logger.warning("watch out")
        parsed = json.loads(stream.getvalue().strip())
        assert parsed["level"] == "WARNING"

    def test_contains_level_error(self):
        logger, stream = self._capture_log_output("corr-err", "svc")
        logger.error("something broke")
        parsed = json.loads(stream.getvalue().strip())
        assert parsed["level"] == "ERROR"

    def test_contains_level_debug(self):
        logger, stream = self._capture_log_output("corr-dbg", "svc")
        logger.debug("detail")
        parsed = json.loads(stream.getvalue().strip())
        assert parsed["level"] == "DEBUG"

    def test_contains_message(self):
        logger, stream = self._capture_log_output("corr-msg", "svc")
        logger.info("important info here")
        parsed = json.loads(stream.getvalue().strip())
        assert parsed["message"] == "important info here"

    def test_exception_info_included(self):
        logger, stream = self._capture_log_output("corr-exc", "svc")
        try:
            raise ValueError("test error")
        except ValueError:
            logger.exception("caught error")
        parsed = json.loads(stream.getvalue().strip())
        assert "exception" in parsed
        assert "ValueError" in parsed["exception"]
        assert "test error" in parsed["exception"]


class TestLoggerIntegration:
    """Integration tests for get_logger producing valid JSON output."""

    def test_get_logger_produces_json_to_stdout(self, capsys):
        logger = get_logger("integration-corr", "integration-svc")
        logger.info("integration test")
        captured = capsys.readouterr()
        # Parse the JSON from stdout
        parsed = json.loads(captured.out.strip())
        assert parsed["correlation_id"] == "integration-corr"
        assert parsed["service_name"] == "integration-svc"
        assert parsed["level"] == "INFO"
        assert parsed["message"] == "integration test"
        assert "timestamp" in parsed
