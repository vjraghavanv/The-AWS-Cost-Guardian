"""NAT Gateway scanner for AWS Cost Guardian."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import boto3

from src.models.resources import ResourceItem
from src.services.scanners.base import BaseScanner

logger = logging.getLogger(__name__)

# Base cost per NAT Gateway per month (us-east-1)
NAT_GATEWAY_BASE_COST: float = 32.40


class NATGatewayScanner(BaseScanner):
    """Scanner for NAT Gateways with CloudWatch traffic metrics."""

    def get_service_name(self) -> str:
        """Return the AWS service name for logging."""
        return "NATGateway"

    def scan(self, region: str) -> list[ResourceItem]:
        """Scan NAT Gateways in the given region.

        Args:
            region: AWS region to scan (e.g., "us-east-1").

        Returns:
            List of ResourceItem objects representing NAT Gateways.
        """
        ec2_client = boto3.client("ec2", region_name=region)
        cloudwatch_client = boto3.client("cloudwatch", region_name=region)

        resources: list[ResourceItem] = []
        next_token: str | None = None

        while True:
            kwargs: dict = {}
            if next_token:
                kwargs["NextToken"] = next_token

            response = ec2_client.describe_nat_gateways(**kwargs)

            for nat_gw in response.get("NatGateways", []):
                try:
                    resource_item = self._process_nat_gateway(
                        nat_gw, region, cloudwatch_client
                    )
                    resources.append(resource_item)
                except Exception:
                    nat_id = nat_gw.get("NatGatewayId", "unknown")
                    logger.exception(
                        "Failed to process NAT Gateway %s in %s",
                        nat_id,
                        region,
                    )

            next_token = response.get("NextToken")
            if not next_token:
                break

        return resources

    def _process_nat_gateway(
        self,
        nat_gw: dict,
        region: str,
        cloudwatch_client,
    ) -> ResourceItem:
        """Process a single NAT Gateway into a ResourceItem."""
        nat_id: str = nat_gw["NatGatewayId"]
        state: str = nat_gw.get("State", "unknown")
        subnet_id: str = nat_gw.get("SubnetId", "unknown")
        vpc_id: str = nat_gw.get("VpcId", "unknown")

        # Retrieve utilization metrics for available gateways
        utilization_metrics: dict[str, float] = {}
        if state == "available":
            utilization_metrics = self._get_cloudwatch_metrics(
                nat_id, cloudwatch_client
            )

        estimated_monthly_cost = NAT_GATEWAY_BASE_COST if state == "available" else 0.0

        return ResourceItem(
            resource_id=nat_id,
            service="NATGateway",
            resource_type="NATGateway",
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
        nat_id: str,
        cloudwatch_client,
    ) -> dict[str, float]:
        """Retrieve CloudWatch metrics for a NAT Gateway over the last 24 hours."""
        now = datetime.now(timezone.utc)
        start_time = now - timedelta(hours=24)
        period = 86400

        metrics: dict[str, float] = {}

        # BytesOutToDestination (Sum)
        try:
            response = cloudwatch_client.get_metric_statistics(
                Namespace="AWS/NATGateway",
                MetricName="BytesOutToDestination",
                Dimensions=[{"Name": "NatGatewayId", "Value": nat_id}],
                StartTime=start_time,
                EndTime=now,
                Period=period,
                Statistics=["Sum"],
            )
            datapoints = response.get("Datapoints", [])
            if datapoints:
                metrics["bytes_out"] = datapoints[0]["Sum"]
        except Exception:
            logger.exception(
                "Failed to retrieve BytesOutToDestination for %s", nat_id
            )

        # BytesOutToSource (Sum)
        try:
            response = cloudwatch_client.get_metric_statistics(
                Namespace="AWS/NATGateway",
                MetricName="BytesOutToSource",
                Dimensions=[{"Name": "NatGatewayId", "Value": nat_id}],
                StartTime=start_time,
                EndTime=now,
                Period=period,
                Statistics=["Sum"],
            )
            datapoints = response.get("Datapoints", [])
            if datapoints:
                metrics["bytes_out_to_source"] = datapoints[0]["Sum"]
        except Exception:
            logger.exception(
                "Failed to retrieve BytesOutToSource for %s", nat_id
            )

        return metrics
