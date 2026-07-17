"""EC2 instance scanner for AWS Cost Guardian."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import boto3

from src.models.resources import ResourceItem
from src.services.scanners.base import BaseScanner

logger = logging.getLogger(__name__)

# Simple cost estimation for common instance types (monthly USD, on-demand, us-east-1)
INSTANCE_COSTS: dict[str, float] = {
    "t2.micro": 8.47,
    "t2.small": 16.94,
    "t2.medium": 33.87,
    "t3.micro": 7.59,
    "t3.small": 15.18,
    "t3.medium": 30.37,
    "t3.large": 60.74,
    "t3.xlarge": 121.47,
    "m5.large": 70.08,
    "m5.xlarge": 140.16,
    "m5.2xlarge": 280.32,
    "c5.large": 62.05,
    "c5.xlarge": 124.10,
    "r5.large": 91.98,
    "r5.xlarge": 183.96,
}


class EC2Scanner(BaseScanner):
    """Scanner for EC2 instances with CloudWatch utilization metrics."""

    def get_service_name(self) -> str:
        """Return the AWS service name for logging."""
        return "EC2"

    def scan(self, region: str) -> list[ResourceItem]:
        """Scan EC2 instances in the given region.

        Args:
            region: AWS region to scan (e.g., "us-east-1").

        Returns:
            List of ResourceItem objects representing EC2 instances.
        """
        ec2_client = boto3.client("ec2", region_name=region)
        cloudwatch_client = boto3.client("cloudwatch", region_name=region)

        resources: list[ResourceItem] = []
        next_token: str | None = None

        while True:
            kwargs: dict = {}
            if next_token:
                kwargs["NextToken"] = next_token

            response = ec2_client.describe_instances(**kwargs)

            for reservation in response.get("Reservations", []):
                for instance in reservation.get("Instances", []):
                    try:
                        resource_item = self._process_instance(
                            instance, region, cloudwatch_client
                        )
                        resources.append(resource_item)
                    except Exception:
                        instance_id = instance.get("InstanceId", "unknown")
                        logger.exception(
                            "Failed to process EC2 instance %s in %s",
                            instance_id,
                            region,
                        )

            next_token = response.get("NextToken")
            if not next_token:
                break

        return resources

    def _process_instance(
        self,
        instance: dict,
        region: str,
        cloudwatch_client,
    ) -> ResourceItem:
        """Process a single EC2 instance into a ResourceItem.

        Args:
            instance: Instance dict from describe_instances response.
            region: AWS region.
            cloudwatch_client: boto3 CloudWatch client.

        Returns:
            ResourceItem for the instance.
        """
        instance_id: str = instance["InstanceId"]
        instance_type: str = instance.get("InstanceType", "unknown")
        state: str = instance.get("State", {}).get("Name", "unknown")

        # Extract tags as a simple dict
        tags: dict[str, str] = {
            tag["Key"]: tag["Value"] for tag in instance.get("Tags", [])
        }

        # Launch time as ISO 8601 string
        launch_time = instance.get("LaunchTime")
        created_at: str | None = None
        if launch_time is not None:
            if isinstance(launch_time, datetime):
                created_at = launch_time.isoformat()
            else:
                created_at = str(launch_time)

        # Retrieve utilization metrics for running instances
        utilization_metrics: dict[str, float] = {}
        if state == "running":
            utilization_metrics = self._get_cloudwatch_metrics(
                instance_id, cloudwatch_client
            )

        # Estimate monthly cost
        estimated_monthly_cost: float = INSTANCE_COSTS.get(instance_type, 0.0)

        return ResourceItem(
            resource_id=instance_id,
            service="EC2",
            resource_type=instance_type,
            region=region,
            state=state,
            tags=tags,
            created_at=created_at,
            utilization_metrics=utilization_metrics,
            estimated_monthly_cost=estimated_monthly_cost,
            last_activity=None,
        )

    def _get_cloudwatch_metrics(
        self,
        instance_id: str,
        cloudwatch_client,
    ) -> dict[str, float]:
        """Retrieve CloudWatch metrics for an EC2 instance over the last 24 hours.

        Args:
            instance_id: EC2 instance ID.
            cloudwatch_client: boto3 CloudWatch client.

        Returns:
            Dictionary with metric keys: cpu_avg, network_in_bytes, network_out_bytes.
        """
        now = datetime.now(timezone.utc)
        start_time = now - timedelta(hours=24)
        period = 86400  # 24 hours in seconds

        metrics: dict[str, float] = {}

        # CPU Utilization (Average)
        try:
            cpu_response = cloudwatch_client.get_metric_statistics(
                Namespace="AWS/EC2",
                MetricName="CPUUtilization",
                Dimensions=[{"Name": "InstanceId", "Value": instance_id}],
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
                "Failed to retrieve CPUUtilization for %s", instance_id
            )

        # Network In (Sum)
        try:
            network_in_response = cloudwatch_client.get_metric_statistics(
                Namespace="AWS/EC2",
                MetricName="NetworkIn",
                Dimensions=[{"Name": "InstanceId", "Value": instance_id}],
                StartTime=start_time,
                EndTime=now,
                Period=period,
                Statistics=["Sum"],
            )
            datapoints = network_in_response.get("Datapoints", [])
            if datapoints:
                metrics["network_in_bytes"] = datapoints[0]["Sum"]
        except Exception:
            logger.exception(
                "Failed to retrieve NetworkIn for %s", instance_id
            )

        # Network Out (Sum)
        try:
            network_out_response = cloudwatch_client.get_metric_statistics(
                Namespace="AWS/EC2",
                MetricName="NetworkOut",
                Dimensions=[{"Name": "InstanceId", "Value": instance_id}],
                StartTime=start_time,
                EndTime=now,
                Period=period,
                Statistics=["Sum"],
            )
            datapoints = network_out_response.get("Datapoints", [])
            if datapoints:
                metrics["network_out_bytes"] = datapoints[0]["Sum"]
        except Exception:
            logger.exception(
                "Failed to retrieve NetworkOut for %s", instance_id
            )

        return metrics
