"""S3 bucket scanner for AWS Cost Guardian."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import boto3

from src.models.resources import ResourceItem
from src.services.scanners.base import BaseScanner

logger = logging.getLogger(__name__)

# S3 Standard storage cost per GB/month
S3_COST_PER_GB: float = 0.023


class S3Scanner(BaseScanner):
    """Scanner for S3 buckets with CloudWatch size metrics."""

    def __init__(self, s3_size_threshold_gb: float = 1.0) -> None:
        """Initialize the S3 scanner.

        Args:
            s3_size_threshold_gb: Only include buckets larger than this threshold.
        """
        self.s3_size_threshold_gb = s3_size_threshold_gb

    def get_service_name(self) -> str:
        """Return the AWS service name for logging."""
        return "S3"

    def scan(self, region: str) -> list[ResourceItem]:
        """Scan S3 buckets, filtering by size threshold.

        Args:
            region: AWS region to scan (e.g., "us-east-1").

        Returns:
            List of ResourceItem objects representing S3 buckets above threshold.
        """
        s3_client = boto3.client("s3", region_name=region)
        cloudwatch_client = boto3.client("cloudwatch", region_name=region)

        resources: list[ResourceItem] = []

        try:
            response = s3_client.list_buckets()
        except Exception:
            logger.exception("Failed to list S3 buckets in %s", region)
            return resources

        for bucket in response.get("Buckets", []):
            try:
                bucket_name = bucket["Name"]

                # Check bucket region — only process buckets in the target region
                # us-east-1 is the default and may not have LocationConstraint
                try:
                    location = s3_client.get_bucket_location(Bucket=bucket_name)
                    bucket_region = location.get("LocationConstraint") or "us-east-1"
                except Exception:
                    logger.debug(
                        "Cannot determine region for bucket %s, skipping",
                        bucket_name,
                    )
                    continue

                if bucket_region != region:
                    continue

                resource_item = self._process_bucket(
                    bucket, region, cloudwatch_client
                )
                if resource_item is not None:
                    resources.append(resource_item)
            except Exception:
                bucket_name = bucket.get("Name", "unknown")
                logger.exception(
                    "Failed to process S3 bucket %s in %s",
                    bucket_name,
                    region,
                )

        return resources

    def _process_bucket(
        self,
        bucket: dict,
        region: str,
        cloudwatch_client,
    ) -> ResourceItem | None:
        """Process a single S3 bucket into a ResourceItem.

        Returns None if the bucket is below the size threshold.
        """
        bucket_name: str = bucket["Name"]

        # Get bucket size from CloudWatch
        size_bytes = self._get_bucket_size(bucket_name, cloudwatch_client)

        # Filter: only include buckets above threshold
        threshold_bytes = self.s3_size_threshold_gb * (1024 ** 3)
        if size_bytes <= threshold_bytes:
            return None

        size_gb = size_bytes / (1024 ** 3)
        estimated_monthly_cost = size_gb * S3_COST_PER_GB

        creation_date = bucket.get("CreationDate")
        created_at: str | None = None
        if creation_date is not None:
            if isinstance(creation_date, datetime):
                created_at = creation_date.isoformat()
            else:
                created_at = str(creation_date)

        return ResourceItem(
            resource_id=bucket_name,
            service="S3",
            resource_type="StandardStorage",
            region=region,
            state="active",
            tags={},
            created_at=created_at,
            utilization_metrics={"size_bytes": size_bytes},
            estimated_monthly_cost=estimated_monthly_cost,
            last_activity=None,
        )

    def _get_bucket_size(
        self,
        bucket_name: str,
        cloudwatch_client,
    ) -> float:
        """Retrieve bucket size from CloudWatch metrics."""
        now = datetime.now(timezone.utc)
        start_time = now - timedelta(days=2)
        period = 86400

        try:
            response = cloudwatch_client.get_metric_statistics(
                Namespace="AWS/S3",
                MetricName="BucketSizeBytes",
                Dimensions=[
                    {"Name": "BucketName", "Value": bucket_name},
                    {"Name": "StorageType", "Value": "StandardStorage"},
                ],
                StartTime=start_time,
                EndTime=now,
                Period=period,
                Statistics=["Average"],
            )
            datapoints = response.get("Datapoints", [])
            if datapoints:
                return datapoints[0]["Average"]
        except Exception:
            logger.exception(
                "Failed to retrieve BucketSizeBytes for %s", bucket_name
            )

        return 0.0
