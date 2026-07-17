"""AWS Cost Guardian Lambda handler — pipeline orchestration entry point."""

import time
import traceback
import uuid
from datetime import datetime, timezone

from src.config.settings import load_settings
from src.services.analyzer import analyze_inventory
from src.services.notifier import send_report
from src.services.report_generator import generate_empty_report, generate_report
from src.services.scanner import scan_all_services
from src.utils.logger import get_logger


def handler(event: dict, context) -> dict:
    """Lambda entry point. Orchestrates the full Cost Guardian pipeline.

    Pipeline: load_settings → scan_all_services → analyze_inventory → generate_report → send_report

    Args:
        event: Lambda event payload (unused, triggered by EventBridge).
        context: Lambda context object with get_remaining_time_in_millis().

    Returns:
        Dict with statusCode 200 on success, 500 on failure.
    """
    correlation_id = str(uuid.uuid4())
    logger = get_logger(correlation_id, "handler")

    start_time = time.time()
    start_timestamp = datetime.now(timezone.utc).isoformat()

    logger.info(
        "Execution started",
        extra={"extra_fields": {"start_timestamp": start_timestamp}},
    )

    try:
        # Step 1: Load settings from Parameter Store
        settings = load_settings()
        timeout_ms = settings.lambda_timeout_seconds * 1000

        # Step 2: Scan all services
        inventory = scan_all_services(settings)

        # Timeout check after scan phase
        _check_timeout(context, timeout_ms, logger)

        # Step 3: Analyze or generate empty report
        if not inventory.items:
            logger.info("Inventory is empty, skipping analysis and generating empty report")
            html = generate_empty_report()
        else:
            analysis = analyze_inventory(inventory)

            # Timeout check after analyze phase
            _check_timeout(context, timeout_ms, logger)

            html = generate_report(analysis)

        # Step 4: Send report
        notification_result = send_report(html, settings)

        # Log execution end
        end_time = time.time()
        duration_seconds = round(end_time - start_time, 2)

        logger.info(
            "Execution completed",
            extra={
                "extra_fields": {
                    "duration_seconds": duration_seconds,
                    "services_scanned": inventory.services_scanned,
                    "resources_found": len(inventory.items),
                    "notification_success": notification_result.success,
                    "notification_method": notification_result.delivery_method,
                }
            },
        )

        return {
            "statusCode": 200,
            "body": {
                "correlation_id": correlation_id,
                "duration_seconds": duration_seconds,
                "resources_found": len(inventory.items),
                "notification_success": notification_result.success,
            },
        }

    except Exception:
        end_time = time.time()
        duration_seconds = round(end_time - start_time, 2)

        logger.exception(
            "Unhandled exception during pipeline execution",
            extra={
                "extra_fields": {
                    "duration_seconds": duration_seconds,
                    "stack_trace": traceback.format_exc(),
                }
            },
        )

        return {
            "statusCode": 500,
            "body": {
                "correlation_id": correlation_id,
                "error": "Pipeline execution failed. See logs for details.",
            },
        }


def _check_timeout(context, timeout_ms: int, logger) -> None:
    """Check if execution has exceeded 80% of the configured timeout.

    Logs a WARNING if remaining time indicates we have used more than 80%
    of the configured Lambda timeout.

    Args:
        context: Lambda context with get_remaining_time_in_millis().
        timeout_ms: Configured timeout in milliseconds.
        logger: Structured logger instance.
    """
    remaining_ms = context.get_remaining_time_in_millis()
    elapsed_ms = timeout_ms - remaining_ms
    threshold_ms = timeout_ms * 0.8

    if elapsed_ms > threshold_ms:
        logger.warning(
            "Approaching timeout threshold",
            extra={
                "extra_fields": {
                    "elapsed_ms": elapsed_ms,
                    "timeout_ms": timeout_ms,
                    "remaining_ms": remaining_ms,
                    "threshold_percent": 80,
                }
            },
        )
