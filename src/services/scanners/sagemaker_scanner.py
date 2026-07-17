"""SageMaker endpoint scanner for AWS Cost Guardian."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import boto3

from src.models.resources import ResourceItem
from src.services.scanners.base import BaseScanner

logger = logging.getLogger(__name__)

# SageMaker instance cost per month (us-east-1, on-demand)
SAGEMAKER_INSTANCE_COSTS: dict[str, float] = {
    "ml.m5.large": 115.00,
    "ml.m5.xlarge": 230.00,
}


class SageMakerScanner(BaseScanner):
    """Scanner for SageMaker endpoints with CloudWatch CPU metrics."""

    def get_service_name(self) -> str:
        """Return the AWS service name for logging."""
        return "SageMaker"

    def scan(self, region: str) -> list[ResourceItem]:
        """Scan SageMaker endpoints in the given region.

        Args:
            region: AWS region to scan (e.g., "us-east-1").

        Returns:
            List of ResourceItem objects representing SageMaker endpoints.
        """
        sagemaker_client = boto3.client("sagemaker", region_name=region)
        cloudwatch_client = boto3.client("cloudwatch", region_name=region)

        resources: list[ResourceItem] = []

        try:
            response = sagemaker_client.list_endpoints()
            endpoints = response.get("Endpoints", [])
        except Exception:
            logger.exception("Failed to list SageMaker endpoints in %s", region)
            return resources

        for endpoint_summary in endpoints:
            try:
                endpoint_name = endpoint_summary["EndpointName"]
                resource_item = self._process_endpoint(
                    endpoint_name, region, sagemaker_client, cloudwatch_client
                )
                resources.append(resource_item)
            except Exception:
                ep_name = endpoint_summary.get("EndpointName", "unknown")
                logger.exception(
                    "Failed to process SageMaker endpoint %s in %s",
                    ep_name,
                    region,
                )

        return resources

    def _process_endpoint(
        self,
        endpoint_name: str,
        region: str,
        sagemaker_client,
        cloudwatch_client,
    ) -> ResourceItem:
        """Process a single SageMaker endpoint into a ResourceItem."""
        endpoint_desc = sagemaker_client.describe_endpoint(
            EndpointName=endpoint_name
        )

        endpoint_status: str = endpoint_desc.get("EndpointStatus", "unknown")

        # Get instance info from production variants
        production_variants = endpoint_desc.get("ProductionVariants", [])
        instance_type = "unknown"
        instance_count = 0
        if production_variants:
            variant = production_variants[0]
            instance_type = variant.get("InstanceType", "unknown")
            instance_count = variant.get("CurrentInstanceCount", 0)

        # Retrieve CloudWatch metrics for InService endpoints
        utilization_metrics: dict[str, float] = {}
        if endpoint_status == "InService":
            utilization_metrics = self._get_cloudwatch_metrics(
                endpoint_name, cloudwatch_client
            )

        # Estimate monthly cost
        per_instance_cost = SAGEMAKER_INSTANCE_COSTS.get(instance_type, 0.0)
        estimated_monthly_cost = per_instance_cost * instance_count

        return ResourceItem(
            resource_id=endpoint_name,
            service="SageMaker",
            resource_type=instance_type,
            region=region,
            state=endpoint_status,
            tags={},
            created_at=None,
            utilization_metrics=utilization_metrics,
            estimated_monthly_cost=estimated_monthly_cost,
            last_activity=None,
        )

    def _get_cloudwatch_metrics(
        self,
        endpoint_name: str,
        cloudwatch_client,
    ) -> dict[str, float]:
        """Retrieve CloudWatch metrics for a SageMaker endpoint over the last 24 hours."""
        now = datetime.now(timezone.utc)
        start_time = now - timedelta(hours=24)
        period = 86400

        metrics: dict[str, float] = {}

        # CPUUtilization (Average)
        try:
            response = cloudwatch_client.get_metric_statistics(
                Namespace="AWS/SageMaker",
                MetricName="CPUUtilization",
                Dimensions=[
                    {"Name": "EndpointName", "Value": endpoint_name},
                    {"Name": "VariantName", "Value": "AllTraffic"},
                ],
                StartTime=start_time,
                EndTime=now,
                Period=period,
                Statistics=["Average"],
            )
            datapoints = response.get("Datapoints", [])
            if datapoints:
                metrics["cpu_avg"] = datapoints[0]["Average"]
        except Exception:
            logger.exception(
                "Failed to retrieve CPUUtilization for %s", endpoint_name
            )

        return metrics
