"""CloudWatch Logs scanner for AWS Cost Guardian."""

from __future__ import annotations

import logging

import boto3

from src.models.resources import ResourceItem
from src.services.scanners.base import BaseScanner

logger = logging.getLogger(__name__)

# CloudWatch Logs storage cost per GB/month
LOGS_COST_PER_GB: float = 0.03

# 1 GB in bytes
ONE_GB_BYTES: float = 1024 ** 3


class CloudWatchLogsScanner(BaseScanner):
    """Scanner for CloudWatch Logs groups."""

    def get_service_name(self) -> str:
        """Return the AWS service name for logging."""
        return "CloudWatchLogs"

    def scan(self, region: str) -> list[ResourceItem]:
        """Scan CloudWatch Logs groups in the given region.

        Args:
            region: AWS region to scan (e.g., "us-east-1").

        Returns:
            List of ResourceItem objects representing log groups
            with no retention policy or stored_bytes > 1GB.
        """
        logs_client = boto3.client("logs", region_name=region)

        resources: list[ResourceItem] = []
        next_token: str | None = None

        while True:
            kwargs: dict = {}
            if next_token:
                kwargs["nextToken"] = next_token

            response = logs_client.describe_log_groups(**kwargs)

            for log_group in response.get("logGroups", []):
                try:
                    resource_item = self._process_log_group(log_group, region)
                    if resource_item is not None:
                        resources.append(resource_item)
                except Exception:
                    lg_name = log_group.get("logGroupName", "unknown")
                    logger.exception(
                        "Failed to process log group %s in %s",
                        lg_name,
                        region,
                    )

            next_token = response.get("nextToken")
            if not next_token:
                break

        return resources

    def _process_log_group(
        self,
        log_group: dict,
        region: str,
    ) -> ResourceItem | None:
        """Process a single log group into a ResourceItem.

        Returns None if the log group has retention set AND stored_bytes <= 1GB.
        """
        log_group_name: str = log_group["logGroupName"]
        retention_in_days: int | None = log_group.get("retentionInDays")
        stored_bytes: int = log_group.get("storedBytes", 0)

        # Only include log groups with no retention policy or stored_bytes > 1GB
        has_no_retention = retention_in_days is None
        exceeds_size = stored_bytes > ONE_GB_BYTES

        if not has_no_retention and not exceeds_size:
            return None

        stored_gb = stored_bytes / ONE_GB_BYTES
        estimated_monthly_cost = stored_gb * LOGS_COST_PER_GB

        utilization_metrics: dict[str, float] = {
            "stored_bytes": float(stored_bytes),
            "retention_days": float(retention_in_days) if retention_in_days else -1.0,
        }

        return ResourceItem(
            resource_id=log_group_name,
            service="CloudWatchLogs",
            resource_type="LogGroup",
            region=region,
            state="active",
            tags={},
            created_at=None,
            utilization_metrics=utilization_metrics,
            estimated_monthly_cost=estimated_monthly_cost,
            last_activity=None,
        )
