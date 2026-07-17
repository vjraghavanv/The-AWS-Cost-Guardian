"""EBS volume scanner for AWS Cost Guardian."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import boto3

from src.models.resources import ResourceItem
from src.services.scanners.base import BaseScanner

logger = logging.getLogger(__name__)

# Cost per GB/month by volume type (us-east-1)
EBS_COST_PER_GB: dict[str, float] = {
    "gp3": 0.08,
    "gp2": 0.10,
    "io1": 0.125,
}

DEFAULT_COST_PER_GB: float = 0.08


class EBSScanner(BaseScanner):
    """Scanner for EBS volumes with CloudWatch IOPS metrics."""

    def get_service_name(self) -> str:
        """Return the AWS service name for logging."""
        return "EBS"

    def scan(self, region: str) -> list[ResourceItem]:
        """Scan EBS volumes in the given region.

        Args:
            region: AWS region to scan (e.g., "us-east-1").

        Returns:
            List of ResourceItem objects representing EBS volumes.
        """
        ec2_client = boto3.client("ec2", region_name=region)
        cloudwatch_client = boto3.client("cloudwatch", region_name=region)

        resources: list[ResourceItem] = []
        next_token: str | None = None

        while True:
            kwargs: dict = {}
            if next_token:
                kwargs["NextToken"] = next_token

            response = ec2_client.describe_volumes(**kwargs)

            for volume in response.get("Volumes", []):
                try:
                    resource_item = self._process_volume(
                        volume, region, cloudwatch_client
                    )
                    resources.append(resource_item)
                except Exception:
                    vol_id = volume.get("VolumeId", "unknown")
                    logger.exception(
                        "Failed to process EBS volume %s in %s",
                        vol_id,
                        region,
                    )

            next_token = response.get("NextToken")
            if not next_token:
                break

        return resources

    def _process_volume(
        self,
        volume: dict,
        region: str,
        cloudwatch_client,
    ) -> ResourceItem:
        """Process a single EBS volume into a ResourceItem."""
        volume_id: str = volume["VolumeId"]
        volume_type: str = volume.get("VolumeType", "unknown")
        size_gb: int = volume.get("Size", 0)
        state: str = volume.get("State", "unknown")
        attachments: list = volume.get("Attachments", [])

        # Retrieve utilization metrics for in-use volumes
        utilization_metrics: dict[str, float] = {}
        if state == "in-use":
            utilization_metrics = self._get_cloudwatch_metrics(
                volume_id, cloudwatch_client
            )

        # Estimate monthly cost based on volume type and size
        cost_per_gb = EBS_COST_PER_GB.get(volume_type, DEFAULT_COST_PER_GB)
        estimated_monthly_cost: float = size_gb * cost_per_gb

        return ResourceItem(
            resource_id=volume_id,
            service="EBS",
            resource_type=volume_type,
            region=region,
            state=state,
            tags={},
            created_at=None,
            utilization_metrics=utilization_metrics,
            estimated_monthly_cost=estimated_monthly_cost,
            last_activity=None,
        )

    def _get_cloudwatch_metrics(
        self,
        volume_id: str,
        cloudwatch_client,
    ) -> dict[str, float]:
        """Retrieve CloudWatch metrics for an EBS volume over the last 24 hours."""
        now = datetime.now(timezone.utc)
        start_time = now - timedelta(hours=24)
        period = 86400

        metrics: dict[str, float] = {}

        # VolumeReadOps (Sum)
        try:
            response = cloudwatch_client.get_metric_statistics(
                Namespace="AWS/EBS",
                MetricName="VolumeReadOps",
                Dimensions=[{"Name": "VolumeId", "Value": volume_id}],
                StartTime=start_time,
                EndTime=now,
                Period=period,
                Statistics=["Sum"],
            )
            datapoints = response.get("Datapoints", [])
            if datapoints:
                metrics["read_ops"] = datapoints[0]["Sum"]
        except Exception:
            logger.exception(
                "Failed to retrieve VolumeReadOps for %s", volume_id
            )

        # VolumeWriteOps (Sum)
        try:
            response = cloudwatch_client.get_metric_statistics(
                Namespace="AWS/EBS",
                MetricName="VolumeWriteOps",
                Dimensions=[{"Name": "VolumeId", "Value": volume_id}],
                StartTime=start_time,
                EndTime=now,
                Period=period,
                Statistics=["Sum"],
            )
            datapoints = response.get("Datapoints", [])
            if datapoints:
                metrics["write_ops"] = datapoints[0]["Sum"]
        except Exception:
            logger.exception(
                "Failed to retrieve VolumeWriteOps for %s", volume_id
            )

        return metrics
