"""Unit tests for the Lambda handler pipeline orchestration."""

from unittest.mock import MagicMock, patch

import pytest

from src.handler import _check_timeout, handler
from src.models.analysis import AnalysisResult, NotificationResult
from src.models.resources import ResourceInventory, ResourceItem
from src.models.settings import Settings


@pytest.fixture
def mock_settings():
    return Settings(
        regions=["us-east-1"],
        recipient_emails=["test@example.com"],
        sender_email="sender@example.com",
        sns_topic_arn="arn:aws:sns:us-east-1:123456789012:alerts",
        s3_size_threshold_gb=50.0,
        lambda_timeout_seconds=900,
    )


@pytest.fixture
def mock_inventory():
    return ResourceInventory(
        scan_timestamp="2024-01-01T00:00:00Z",
        regions_scanned=["us-east-1"],
        services_scanned=["EC2", "RDS"],
        services_failed=[],
        items=[
            ResourceItem(
                resource_id="i-12345",
                service="EC2",
                resource_type="t3.micro",
                region="us-east-1",
                state="running",
                utilization_metrics={"cpu_avg": 5.0},
                estimated_monthly_cost=10.0,
            )
        ],
        total_estimated_monthly_cost=10.0,
    )


@pytest.fixture
def mock_empty_inventory():
    return ResourceInventory(
        scan_timestamp="2024-01-01T00:00:00Z",
        regions_scanned=["us-east-1"],
        services_scanned=[],
        services_failed=[],
        items=[],
        total_estimated_monthly_cost=0.0,
    )


@pytest.fixture
def mock_analysis_result():
    return AnalysisResult(
        scan_timestamp="2024-01-01T00:00:00Z",
        total_estimated_monthly_savings=50.0,
        idle_resources=[],
        underutilized_resources=[],
        top_actions=[],
        all_recommendations=[],
        summary="All good.",
    )


@pytest.fixture
def mock_notification_result():
    return NotificationResult(
        success=True,
        delivery_method="ses",
        message_id="msg-123",
        error=None,
    )


@pytest.fixture
def mock_context():
    ctx = MagicMock()
    ctx.get_remaining_time_in_millis.return_value = 800000  # 800s remaining
    return ctx


class TestHandlerSuccess:
    """Test the successful pipeline path."""

    @patch("src.handler.send_report")
    @patch("src.handler.generate_report")
    @patch("src.handler.analyze_inventory")
    @patch("src.handler.scan_all_services")
    @patch("src.handler.load_settings")
    def test_full_pipeline_success(
        self,
        mock_load_settings,
        mock_scan,
        mock_analyze,
        mock_gen_report,
        mock_send,
        mock_settings,
        mock_inventory,
        mock_analysis_result,
        mock_notification_result,
        mock_context,
    ):
        mock_load_settings.return_value = mock_settings
        mock_scan.return_value = mock_inventory
        mock_analyze.return_value = mock_analysis_result
        mock_gen_report.return_value = "<html>report</html>"
        mock_send.return_value = mock_notification_result

        result = handler({}, mock_context)

        assert result["statusCode"] == 200
        assert result["body"]["resources_found"] == 1
        assert result["body"]["notification_success"] is True
        assert "correlation_id" in result["body"]

    @patch("src.handler.send_report")
    @patch("src.handler.generate_report")
    @patch("src.handler.analyze_inventory")
    @patch("src.handler.scan_all_services")
    @patch("src.handler.load_settings")
    def test_pipeline_ordering(
        self,
        mock_load_settings,
        mock_scan,
        mock_analyze,
        mock_gen_report,
        mock_send,
        mock_settings,
        mock_inventory,
        mock_analysis_result,
        mock_notification_result,
        mock_context,
    ):
        """Verify pipeline components are called in correct order."""
        call_order = []

        mock_load_settings.side_effect = lambda: (call_order.append("load_settings"), mock_settings)[1]
        mock_scan.side_effect = lambda s: (call_order.append("scan"), mock_inventory)[1]
        mock_analyze.side_effect = lambda i: (call_order.append("analyze"), mock_analysis_result)[1]
        mock_gen_report.side_effect = lambda a: (call_order.append("generate_report"), "<html></html>")[1]
        mock_send.side_effect = lambda h, s: (call_order.append("send_report"), mock_notification_result)[1]

        handler({}, mock_context)

        assert call_order == [
            "load_settings",
            "scan",
            "analyze",
            "generate_report",
            "send_report",
        ]


class TestHandlerEmptyInventory:
    """Test the empty inventory branch."""

    @patch("src.handler.send_report")
    @patch("src.handler.generate_empty_report")
    @patch("src.handler.analyze_inventory")
    @patch("src.handler.scan_all_services")
    @patch("src.handler.load_settings")
    def test_empty_inventory_skips_analysis(
        self,
        mock_load_settings,
        mock_scan,
        mock_analyze,
        mock_gen_empty,
        mock_send,
        mock_settings,
        mock_empty_inventory,
        mock_notification_result,
        mock_context,
    ):
        mock_load_settings.return_value = mock_settings
        mock_scan.return_value = mock_empty_inventory
        mock_gen_empty.return_value = "<html>empty</html>"
        mock_send.return_value = mock_notification_result

        result = handler({}, mock_context)

        assert result["statusCode"] == 200
        mock_analyze.assert_not_called()
        mock_gen_empty.assert_called_once()


class TestHandlerErrorHandling:
    """Test error handling and exception logging."""

    @patch("src.handler.load_settings")
    def test_config_error_returns_500(self, mock_load_settings, mock_context):
        from src.models.exceptions import ConfigError

        mock_load_settings.side_effect = ConfigError("Missing param")

        result = handler({}, mock_context)

        assert result["statusCode"] == 500
        assert "correlation_id" in result["body"]
        assert "error" in result["body"]

    @patch("src.handler.scan_all_services")
    @patch("src.handler.load_settings")
    def test_scan_error_returns_500(
        self, mock_load_settings, mock_scan, mock_settings, mock_context
    ):
        mock_load_settings.return_value = mock_settings
        mock_scan.side_effect = RuntimeError("Scan failed")

        result = handler({}, mock_context)

        assert result["statusCode"] == 500


class TestTimeoutMonitoring:
    """Test timeout monitoring logic."""

    def test_no_warning_below_threshold(self, mock_context):
        """No warning when elapsed time is below 80% of timeout."""
        logger = MagicMock()
        # 900s timeout, 800s remaining → 100s elapsed → 11% used
        mock_context.get_remaining_time_in_millis.return_value = 800000
        timeout_ms = 900000

        _check_timeout(mock_context, timeout_ms, logger)

        logger.warning.assert_not_called()

    def test_warning_at_80_percent(self, mock_context):
        """Warning logged when elapsed time exceeds 80% of timeout."""
        logger = MagicMock()
        # 900s timeout, 100s remaining → 800s elapsed → 88.9% used
        mock_context.get_remaining_time_in_millis.return_value = 100000
        timeout_ms = 900000

        _check_timeout(mock_context, timeout_ms, logger)

        logger.warning.assert_called_once()
        call_args = logger.warning.call_args
        assert "timeout" in call_args[0][0].lower() or "Approaching" in call_args[0][0]

    def test_no_warning_at_exactly_80_percent(self, mock_context):
        """No warning when elapsed is exactly at 80% boundary."""
        logger = MagicMock()
        # 900s timeout, 180s remaining → 720s elapsed → exactly 80%
        mock_context.get_remaining_time_in_millis.return_value = 180000
        timeout_ms = 900000

        _check_timeout(mock_context, timeout_ms, logger)

        # elapsed_ms (720000) is not > threshold_ms (720000), no warning
        logger.warning.assert_not_called()
