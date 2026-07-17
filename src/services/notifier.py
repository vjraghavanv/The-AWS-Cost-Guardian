"""Email notifier with SES delivery and SNS fallback for AWS Cost Guardian."""

import logging

import boto3
from botocore.exceptions import ClientError

from src.models.analysis import NotificationResult
from src.models.exceptions import NotificationError
from src.models.settings import Settings
from src.utils.retry import with_retry

logger = logging.getLogger(__name__)


def send_report(html_body: str, settings: Settings) -> NotificationResult:
    """Send HTML cost report via SES email with SNS fallback.

    Attempts to send the report as an HTML email via SES. If SES fails
    after all retry attempts, publishes an alert to the configured SNS topic.

    Args:
        html_body: The rendered HTML report content.
        settings: Application settings with email and SNS configuration.

    Returns:
        NotificationResult indicating delivery status and method used.
    """
    try:
        message_id = _send_ses_email(html_body, settings)
        logger.info("SES email sent successfully. MessageId: %s", message_id)
        return NotificationResult(
            success=True,
            delivery_method="ses",
            message_id=message_id,
            error=None,
        )
    except (NotificationError, ClientError) as ses_exc:
        logger.warning(
            "SES delivery failed after retries: %s. Attempting SNS fallback.",
            str(ses_exc),
        )
        try:
            message_id = _publish_sns_alert(settings)
            logger.info(
                "SNS fallback alert published successfully. MessageId: %s",
                message_id,
            )
            return NotificationResult(
                success=True,
                delivery_method="sns_fallback",
                message_id=message_id,
                error=None,
            )
        except (ClientError, Exception) as sns_exc:
            logger.error("SNS fallback also failed: %s", str(sns_exc))
            return NotificationResult(
                success=False,
                delivery_method="sns_fallback",
                message_id=None,
                error=str(sns_exc),
            )


@with_retry(max_retries=3, base_delay=1.0, max_delay=30.0, exceptions=(NotificationError,))
def _send_ses_email(html_body: str, settings: Settings) -> str:
    """Send HTML email via SES.

    Decorated with retry (3 retries, exponential backoff).

    Args:
        html_body: The HTML content for the email body.
        settings: Application settings with sender and recipient info.

    Returns:
        The SES MessageId on success.

    Raises:
        NotificationError: If the SES send_email call fails.
    """
    try:
        ses_client = boto3.client("ses")
        response = ses_client.send_email(
            Source=settings.sender_email,
            Destination={
                "ToAddresses": settings.recipient_emails,
            },
            Message={
                "Subject": {
                    "Data": "AWS Cost Guardian - Daily Cost Report",
                    "Charset": "UTF-8",
                },
                "Body": {
                    "Html": {
                        "Data": html_body,
                        "Charset": "UTF-8",
                    },
                },
            },
        )
        return response["MessageId"]
    except ClientError as exc:
        raise NotificationError(
            f"SES send_email failed: {exc.response['Error']['Message']}"
        ) from exc


def _publish_sns_alert(settings: Settings) -> str:
    """Publish fallback alert to SNS topic.

    Called when SES delivery fails after all retry attempts.

    Args:
        settings: Application settings with SNS topic ARN.

    Returns:
        The SNS MessageId on success.

    Raises:
        ClientError: If the SNS publish call fails.
    """
    sns_client = boto3.client("sns")
    response = sns_client.publish(
        TopicArn=settings.sns_topic_arn,
        Subject="Cost Guardian Report - SES Delivery Failed",
        Message="The Cost Guardian report could not be delivered via email. Please check CloudWatch logs.",
    )
    return response["MessageId"]
