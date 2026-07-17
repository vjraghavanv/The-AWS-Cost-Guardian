"""Elastic IP scanner for AWS Cost Guardian."""

from __future__ import annotations

import logging

import boto3

from src.models.resources import ResourceItem
from src.services.scanners.base import BaseScanner

logger = logging.getLogger(__name__)

# Unattached EIP cost per month
UNATTACHED_EIP_COST: float = 3.65


class EIPScanner(BaseScanner):
    """Scanner for Elastic IP addresses."""

    def get_service_name(self) -> str:
        """Return the AWS service name for logging."""
        return "ElasticIP"

    def scan(self, region: str) -> list[ResourceItem]:
        """Scan Elastic IPs in the given region.

        Args:
            region: AWS region to scan (e.g., "us-east-1").

        Returns:
            List of ResourceItem objects representing Elastic IPs.
        """
        ec2_client = boto3.client("ec2", region_name=region)

        resources: list[ResourceItem] = []

        try:
            response = ec2_client.describe_addresses()
        except Exception:
            logger.exception("Failed to describe addresses in %s", region)
            return resources

        for address in response.get("Addresses", []):
            try:
                resource_item = self._process_address(address, region)
                resources.append(resource_item)
            except Exception:
                alloc_id = address.get("AllocationId", "unknown")
                logger.exception(
                    "Failed to process Elastic IP %s in %s",
                    alloc_id,
                    region,
                )

        return resources

    def _process_address(
        self,
        address: dict,
        region: str,
    ) -> ResourceItem:
        """Process a single Elastic IP into a ResourceItem."""
        allocation_id: str = address.get("AllocationId", "unknown")
        association_id: str | None = address.get("AssociationId")
        public_ip: str = address.get("PublicIp", "unknown")

        state = "associated" if association_id else "unattached"
        estimated_monthly_cost = 0.0 if association_id else UNATTACHED_EIP_COST

        return ResourceItem(
            resource_id=allocation_id,
            service="ElasticIP",
            resource_type="EIP",
            region=region,
            state=state,
            tags={},
            created_at=None,
            utilization_metrics={},
            estimated_monthly_cost=estimated_monthly_cost,
            last_activity=None,
        )
