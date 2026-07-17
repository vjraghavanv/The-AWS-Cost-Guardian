"""Lambda function scanner for AWS Cost Guardian."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import boto3

from src.models.resources import ResourceItem
from src.services.scanners.base import BaseScanner

logger = logging.getLogger(__name__)


class LambdaScanner(BaseScanner):
    """Scanner for Lambda functions with CloudWatch invocation metrics."""

    def get_service_name(self) -> str:
        """Return the AWS service name for logging."""
        return "Lambda"

    def scan(self, region: str) -> list[ResourceItem]:
        """Scan Lambda functions in the given region.

        Args:
            region: AWS region to scan (e.g., "us-east-1").

        Returns:
            List of ResourceItem objects representing Lambda functions.
        """
        lambda_client = boto3.client("lambda", region_name=region)
        cloudwatch_client = boto3.client("cloudwatch", region_name=region)

        resources: list[ResourceItem] = []
        next_marker: str | None = None

        while True:
            kwargs: dict = {}
            if next_marker:
                kwargs["Marker"] = next_marker

            response = lambda_client.list_functions(**kwargs)

            for function in response.get("Functions", []):
                try:
                    resource_item = self._process_function(
                        function, region, cloudwatch_client
                    )
                    resources.append(resource_item)
                except Exception:
                    fn_name = function.get("FunctionName", "unknown")
                    logger.exception(
                        "Failed to process Lambda function %s in %s",
                        fn_name,
                        region,
                    )

            next_marker = response.get("NextMarker")
            if not next_marker:
                break

        return resources

    def _process_function(
        self,
        function: dict,
        region: str,
        cloudwatch_client,
    ) -> ResourceItem:
        """Process a single Lambda function into a ResourceItem."""
        fn_name: str = function["FunctionName"]
        runtime: str = function.get("Runtime", "unknown")
        memory_size: int = function.get("MemorySize", 128)
        timeout: int = function.get("Timeout", 3)
        last_modified: str | None = function.get("LastModified")

        # Retrieve utilization metrics
        utilization_metrics = self._get_cloudwatch_metrics(
            fn_name, cloudwatch_client
        )

        # Estimate monthly cost
        estimated_monthly_cost = self._estimate_cost(
            memory_size, utilization_metrics
        )

        return ResourceItem(
            resource_id=fn_name,
            service="Lambda",
            resource_type=runtime,
            region=region,
            state="active",
            tags={},
            created_at=last_modified,
            utilization_metrics=utilization_metrics,
            estimated_monthly_cost=estimated_monthly_cost,
            last_activity=last_modified,
        )

    def _get_cloudwatch_metrics(
        self,
        fn_name: str,
        cloudwatch_client,
    ) -> dict[str, float]:
        """Retrieve CloudWatch metrics for a Lambda function over the last 24 hours."""
        now = datetime.now(timezone.utc)
        start_time = now - timedelta(hours=24)
        period = 86400

        metrics: dict[str, float] = {}

        # Invocations (Sum)
        try:
            response = cloudwatch_client.get_metric_statistics(
                Namespace="AWS/Lambda",
                MetricName="Invocations",
                Dimensions=[{"Name": "FunctionName", "Value": fn_name}],
                StartTime=start_time,
                EndTime=now,
                Period=period,
                Statistics=["Sum"],
            )
            datapoints = response.get("Datapoints", [])
            if datapoints:
                metrics["invocations_24h"] = datapoints[0]["Sum"]
        except Exception:
            logger.exception(
                "Failed to retrieve Invocations for %s", fn_name
            )

        # Duration (Average)
        try:
            response = cloudwatch_client.get_metric_statistics(
                Namespace="AWS/Lambda",
                MetricName="Duration",
                Dimensions=[{"Name": "FunctionName", "Value": fn_name}],
                StartTime=start_time,
                EndTime=now,
                Period=period,
                Statistics=["Average"],
            )
            datapoints = response.get("Datapoints", [])
            if datapoints:
                metrics["avg_duration_ms"] = datapoints[0]["Average"]
        except Exception:
            logger.exception(
                "Failed to retrieve Duration for %s", fn_name
            )

        return metrics

    def _estimate_cost(
        self,
        memory_mb: int,
        utilization_metrics: dict[str, float],
    ) -> float:
        """Estimate monthly cost based on memory and invocations."""
        invocations_24h = utilization_metrics.get("invocations_24h", 0.0)
        avg_duration_ms = utilization_metrics.get("avg_duration_ms", 0.0)

        if invocations_24h == 0:
            return 0.0

        # Cost: memory_mb * price_per_gb_second * duration_seconds * invocations * 30 days
        # Price per GB-second: $0.0000166667
        duration_seconds = avg_duration_ms / 1000.0
        memory_gb = memory_mb / 1024.0
        daily_cost = memory_gb * 0.0000166667 * duration_seconds * invocations_24h
        monthly_cost = daily_cost * 30.0

        return monthly_cost
