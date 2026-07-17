"""RDS instance scanner for AWS Cost Guardian."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import boto3

from src.models.resources import ResourceItem
from src.services.scanners.base import BaseScanner

logger = logging.getLogger(__name__)

# Simple cost estimation for common RDS instance types (monthly USD, on-demand, us-east-1)
RDS_INSTANCE_COSTS: dict[str, float] = {
    "db.t3.micro": 12.41,
    "db.t3.small": 24.82,
    "db.t3.medium": 49.64,
    "db.t3.large": 99.28,
    "db.r5.large": 172.80,
    "db.r5.xlarge": 345.60,
    "db.r5.2xlarge": 691.20,
    "db.m5.large": 124.10,
    "db.m5.xlarge": 248.20,
}


class RDSScanner(BaseScanner):
    """Scanner for RDS DB instances with CloudWatch utilization metrics."""

    def get_service_name(self) -> str:
        """Return the AWS service name for logging."""
        return "RDS"

    def scan(self, region: str) -> list[ResourceItem]:
        """Scan RDS DB instances in the given region.

        Args:
            region: AWS region to scan (e.g., "us-east-1").

        Returns:
            List of ResourceItem objects representing RDS DB instances.
        """
        rds_client = boto3.client("rds", region_name=region)
        cloudwatch_client = boto3.client("cloudwatch", region_name=region)

        resources: list[ResourceItem] = []
        marker: str | None = None

        while True:
            kwargs: dict = {}
            if marker:
                kwargs["Marker"] = marker

            response = rds_client.describe_db_instances(**kwargs)

            for db_instance in response.get("DBInstances", []):
                try:
                    resource_item = self._process_db_instance(
                        db_instance, region, cloudwatch_client
                    )
                    resources.append(resource_item)
                except Exception:
                    db_id = db_instance.get("DBInstanceIdentifier", "unknown")
                    logger.exception(
                        "Failed to process RDS instance %s in %s",
                        db_id,
                        region,
                    )

            marker = response.get("Marker")
            if not marker:
                break

        return resources

    def _process_db_instance(
        self,
        db_instance: dict,
        region: str,
        cloudwatch_client,
    ) -> ResourceItem:
        """Process a single RDS DB instance into a ResourceItem.

        Args:
            db_instance: DB instance dict from describe_db_instances response.
            region: AWS region.
            cloudwatch_client: boto3 CloudWatch client.

        Returns:
            ResourceItem for the DB instance.
        """
        db_id: str = db_instance["DBInstanceIdentifier"]
        db_class: str = db_instance.get("DBInstanceClass", "unknown")
        state: str = db_instance.get("DBInstanceStatus", "unknown")

        # Instance create time as ISO 8601 string
        create_time = db_instance.get("InstanceCreateTime")
        created_at: str | None = None
        if create_time is not None:
            if isinstance(create_time, datetime):
                created_at = create_time.isoformat()
            else:
                created_at = str(create_time)

        # Retrieve utilization metrics for available instances
        utilization_metrics: dict[str, float] = {}
        if state == "available":
            utilization_metrics = self._get_cloudwatch_metrics(
                db_id, cloudwatch_client
            )

        # Estimate monthly cost
        estimated_monthly_cost: float = RDS_INSTANCE_COSTS.get(db_class, 0.0)

        return ResourceItem(
            resource_id=db_id,
            service="RDS",
            resource_type=db_class,
            region=region,
            state=state,
            tags={},
            created_at=created_at,
            utilization_metrics=utilization_metrics,
            estimated_monthly_cost=estimated_monthly_cost,
            last_activity=None,
        )

    def _get_cloudwatch_metrics(
        self,
        db_id: str,
        cloudwatch_client,
    ) -> dict[str, float]:
        """Retrieve CloudWatch metrics for an RDS instance over the last 24 hours.

        Args:
            db_id: RDS DB instance identifier.
            cloudwatch_client: boto3 CloudWatch client.

        Returns:
            Dictionary with metric keys: cpu_avg, connections_avg, free_storage_bytes.
        """
        now = datetime.now(timezone.utc)
        start_time = now - timedelta(hours=24)
        period = 86400  # 24 hours in seconds

        metrics: dict[str, float] = {}

        # CPU Utilization (Average)
        try:
            cpu_response = cloudwatch_client.get_metric_statistics(
                Namespace="AWS/RDS",
                MetricName="CPUUtilization",
                Dimensions=[{"Name": "DBInstanceIdentifier", "Value": db_id}],
                StartTime=start_time,
                EndTime=now,
                Period=period,
                Statistics=["Average"],
            )
            datapoints = cpu_response.get("Datapoints", [])
            if datapoints:
                metrics["cpu_avg"] = datapoints[0]["Average"]
        except Exception:
            logger.exception(
                "Failed to retrieve CPUUtilization for %s", db_id
            )

        # Database Connections (Average)
        try:
            connections_response = cloudwatch_client.get_metric_statistics(
                Namespace="AWS/RDS",
                MetricName="DatabaseConnections",
                Dimensions=[{"Name": "DBInstanceIdentifier", "Value": db_id}],
                StartTime=start_time,
                EndTime=now,
                Period=period,
                Statistics=["Average"],
            )
            datapoints = connections_response.get("Datapoints", [])
            if datapoints:
                metrics["connections_avg"] = datapoints[0]["Average"]
        except Exception:
            logger.exception(
                "Failed to retrieve DatabaseConnections for %s", db_id
            )

        # Free Storage Space (Average)
        try:
            storage_response = cloudwatch_client.get_metric_statistics(
                Namespace="AWS/RDS",
                MetricName="FreeStorageSpace",
                Dimensions=[{"Name": "DBInstanceIdentifier", "Value": db_id}],
                StartTime=start_time,
                EndTime=now,
                Period=period,
                Statistics=["Average"],
            )
            datapoints = storage_response.get("Datapoints", [])
            if datapoints:
                metrics["free_storage_bytes"] = datapoints[0]["Average"]
        except Exception:
            logger.exception(
                "Failed to retrieve FreeStorageSpace for %s", db_id
            )

        return metrics
