"""Load Balancer scanner for AWS Cost Guardian."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import boto3

from src.models.resources import ResourceItem
from src.services.scanners.base import BaseScanner

logger = logging.getLogger(__name__)

# Base cost per Load Balancer per month (us-east-1)
LB_BASE_COST: float = 16.20


class LoadBalancerScanner(BaseScanner):
    """Scanner for Application and Network Load Balancers with CloudWatch metrics."""

    def get_service_name(self) -> str:
        """Return the AWS service name for logging."""
        return "ELB"

    def scan(self, region: str) -> list[ResourceItem]:
        """Scan Load Balancers in the given region.

        Args:
            region: AWS region to scan (e.g., "us-east-1").

        Returns:
            List of ResourceItem objects representing Load Balancers.
        """
        elbv2_client = boto3.client("elbv2", region_name=region)
        cloudwatch_client = boto3.client("cloudwatch", region_name=region)

        resources: list[ResourceItem] = []
        marker: str | None = None

        while True:
            kwargs: dict = {}
            if marker:
                kwargs["Marker"] = marker

            response = elbv2_client.describe_load_balancers(**kwargs)

            for lb in response.get("LoadBalancers", []):
                try:
                    resource_item = self._process_load_balancer(
                        lb, region, cloudwatch_client
                    )
                    resources.append(resource_item)
                except Exception:
                    lb_arn = lb.get("LoadBalancerArn", "unknown")
                    logger.exception(
                        "Failed to process Load Balancer %s in %s",
                        lb_arn,
                        region,
                    )

            marker = response.get("NextMarker")
            if not marker:
                break

        return resources

    def _process_load_balancer(
        self,
        lb: dict,
        region: str,
        cloudwatch_client,
    ) -> ResourceItem:
        """Process a single Load Balancer into a ResourceItem."""
        lb_arn: str = lb["LoadBalancerArn"]
        lb_type: str = lb.get("Type", "unknown")
        state_obj = lb.get("State", {})
        state: str = state_obj.get("Code", "unknown") if isinstance(state_obj, dict) else "unknown"

        # Retrieve utilization metrics for active load balancers
        utilization_metrics: dict[str, float] = {}
        if state == "active":
            utilization_metrics = self._get_cloudwatch_metrics(
                lb_arn, lb_type, cloudwatch_client
            )

        estimated_monthly_cost = LB_BASE_COST

        return ResourceItem(
            resource_id=lb_arn,
            service="ELB",
            resource_type=lb_type,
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
        lb_arn: str,
        lb_type: str,
        cloudwatch_client,
    ) -> dict[str, float]:
        """Retrieve CloudWatch metrics for a Load Balancer over the last 24 hours."""
        now = datetime.now(timezone.utc)
        start_time = now - timedelta(hours=24)
        period = 86400

        metrics: dict[str, float] = {}

        # Extract the ARN suffix after "loadbalancer/"
        lb_suffix = ""
        if "loadbalancer/" in lb_arn:
            lb_suffix = lb_arn.split("loadbalancer/")[1]

        if lb_type == "application":
            # RequestCount (Sum) for ALB
            try:
                response = cloudwatch_client.get_metric_statistics(
                    Namespace="AWS/ApplicationELB",
                    MetricName="RequestCount",
                    Dimensions=[{"Name": "LoadBalancer", "Value": lb_suffix}],
                    StartTime=start_time,
                    EndTime=now,
                    Period=period,
                    Statistics=["Sum"],
                )
                datapoints = response.get("Datapoints", [])
                if datapoints:
                    metrics["request_count"] = datapoints[0]["Sum"]
            except Exception:
                logger.exception(
                    "Failed to retrieve RequestCount for %s", lb_arn
                )
        elif lb_type == "network":
            # ActiveFlowCount (Average) for NLB
            try:
                response = cloudwatch_client.get_metric_statistics(
                    Namespace="AWS/NetworkELB",
                    MetricName="ActiveFlowCount",
                    Dimensions=[{"Name": "LoadBalancer", "Value": lb_suffix}],
                    StartTime=start_time,
                    EndTime=now,
                    Period=period,
                    Statistics=["Average"],
                )
                datapoints = response.get("Datapoints", [])
                if datapoints:
                    metrics["active_connections"] = datapoints[0]["Average"]
            except Exception:
                logger.exception(
                    "Failed to retrieve ActiveFlowCount for %s", lb_arn
                )

        return metrics
