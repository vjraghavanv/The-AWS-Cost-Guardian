"""Unit tests for the email notifier with SNS fallback."""

from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError

from src.models.analysis import NotificationResult
from src.models.settings import Settings
from src.services.notifier import _publish_sns_alert, _send_ses_email, send_report


@pytest.fixture
def settings():
    """Create test settings."""
    return Settings(
        regions=["us-east-1"],
        recipient_emails=["user@example.com", "admin@example.com"],
        sender_email="noreply@costguardian.example.com",
        sns_topic_arn="arn:aws:sns:us-east-1:123456789012:cost-guardian-alerts",
        s3_size_threshold_gb=50.0,
        lambda_timeout_seconds=900,
    )


@pytest.fixture
def sample_html():
    """Sample HTML body for testing."""
    return "<html><body><h1>Cost Report</h1></body></html>"


class TestSendReport:
    """Tests for the send_report function."""

    @patch("src.services.notifier._send_ses_email")
    def test_successful_ses_delivery(self, mock_ses, sample_html, settings):
        """Test successful email delivery via SES."""
        mock_ses.return_value = "ses-message-id-123"

        result = send_report(sample_html, settings)

        assert result.success is True
        assert result.delivery_method == "ses"
        assert result.message_id == "ses-message-id-123"
        assert result.error is None
        mock_ses.assert_called_once_with(sample_html, settings)

    @patch("src.services.notifier._publish_sns_alert")
    @patch("src.services.notifier._send_ses_email")
    def test_ses_failure_triggers_sns_fallback(
        self, mock_ses, mock_sns, sample_html, settings
    ):
        """Test that SES failure triggers SNS fallback."""
        from src.models.exceptions import NotificationError

        mock_ses.side_effect = NotificationError("SES failed")
        mock_sns.return_value = "sns-message-id-456"

        result = send_report(sample_html, settings)

        assert result.success is True
        assert result.delivery_method == "sns_fallback"
        assert result.message_id == "sns-message-id-456"
        assert result.error is None
        mock_sns.assert_called_once_with(settings)

    @patch("src.services.notifier._publish_sns_alert")
    @patch("src.services.notifier._send_ses_email")
    def test_both_ses_and_sns_fail(self, mock_ses, mock_sns, sample_html, settings):
        """Test that both SES and SNS failure returns error result."""
        from src.models.exceptions import NotificationError

        mock_ses.side_effect = NotificationError("SES failed")
        mock_sns.side_effect = ClientError(
            {"Error": {"Code": "InvalidParameter", "Message": "SNS failed"}},
            "Publish",
        )

        result = send_report(sample_html, settings)

        assert result.success is False
        assert result.delivery_method == "sns_fallback"
        assert result.message_id is None
        assert "SNS failed" in result.error


class TestSendSesEmail:
    """Tests for the _send_ses_email function."""

    @patch("src.services.notifier.boto3.client")
    def test_successful_send(self, mock_boto_client, sample_html, settings):
        """Test successful SES email send."""
        mock_ses = MagicMock()
        mock_ses.send_email.return_value = {"MessageId": "msg-abc-123"}
        mock_boto_client.return_value = mock_ses

        result = _send_ses_email(sample_html, settings)

        assert result == "msg-abc-123"
        mock_boto_client.assert_called_with("ses")
        mock_ses.send_email.assert_called_once_with(
            Source="noreply@costguardian.example.com",
            Destination={
                "ToAddresses": ["user@example.com", "admin@example.com"],
            },
            Message={
                "Subject": {
                    "Data": "AWS Cost Guardian - Daily Cost Report",
                    "Charset": "UTF-8",
                },
                "Body": {
                    "Html": {
                        "Data": sample_html,
                        "Charset": "UTF-8",
                    },
                },
            },
        )

    @patch("src.services.notifier.boto3.client")
    def test_ses_client_error_raises_notification_error(
        self, mock_boto_client, sample_html, settings
    ):
        """Test that ClientError from SES is wrapped in NotificationError."""
        from src.models.exceptions import NotificationError

        mock_ses = MagicMock()
        mock_ses.send_email.side_effect = ClientError(
            {"Error": {"Code": "MessageRejected", "Message": "Email rejected"}},
            "SendEmail",
        )
        mock_boto_client.return_value = mock_ses

        with pytest.raises(NotificationError, match="SES send_email failed"):
            _send_ses_email(sample_html, settings)


class TestPublishSnsAlert:
    """Tests for the _publish_sns_alert function."""

    @patch("src.services.notifier.boto3.client")
    def test_successful_publish(self, mock_boto_client, settings):
        """Test successful SNS alert publish."""
        mock_sns = MagicMock()
        mock_sns.publish.return_value = {"MessageId": "sns-msg-789"}
        mock_boto_client.return_value = mock_sns

        result = _publish_sns_alert(settings)

        assert result == "sns-msg-789"
        mock_boto_client.assert_called_with("sns")
        mock_sns.publish.assert_called_once_with(
            TopicArn="arn:aws:sns:us-east-1:123456789012:cost-guardian-alerts",
            Subject="Cost Guardian Report - SES Delivery Failed",
            Message="The Cost Guardian report could not be delivered via email. Please check CloudWatch logs.",
        )

    @patch("src.services.notifier.boto3.client")
    def test_sns_publish_client_error(self, mock_boto_client, settings):
        """Test that ClientError from SNS is raised."""
        mock_sns = MagicMock()
        mock_sns.publish.side_effect = ClientError(
            {"Error": {"Code": "NotFound", "Message": "Topic not found"}},
            "Publish",
        )
        mock_boto_client.return_value = mock_sns

        with pytest.raises(ClientError):
            _publish_sns_alert(settings)
