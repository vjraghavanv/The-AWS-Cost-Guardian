"""EKS cluster scanner for AWS Cost Guardian."""

from __future__ import annotations

import logging

import boto3

from src.models.resources import ResourceItem
from src.services.scanners.base import BaseScanner

logger = logging.getLogger(__name__)

# EKS control plane cost per cluster per month (us-east-1)
EKS_CLUSTER_COST: float = 73.00


class EKSScanner(BaseScanner):
    """Scanner for EKS clusters."""

    def get_service_name(self) -> str:
        """Return the AWS service name for logging."""
        return "EKS"

    def scan(self, region: str) -> list[ResourceItem]:
        """Scan EKS clusters in the given region.

        Args:
            region: AWS region to scan (e.g., "us-east-1").

        Returns:
            List of ResourceItem objects representing EKS clusters.
        """
        eks_client = boto3.client("eks", region_name=region)

        resources: list[ResourceItem] = []

        try:
            response = eks_client.list_clusters()
            cluster_names: list[str] = response.get("clusters", [])
        except Exception:
            logger.exception("Failed to list EKS clusters in %s", region)
            return resources

        for cluster_name in cluster_names:
            try:
                resource_item = self._process_cluster(
                    cluster_name, region, eks_client
                )
                resources.append(resource_item)
            except Exception:
                logger.exception(
                    "Failed to process EKS cluster %s in %s",
                    cluster_name,
                    region,
                )

        return resources

    def _process_cluster(
        self,
        cluster_name: str,
        region: str,
        eks_client,
    ) -> ResourceItem:
        """Process a single EKS cluster into a ResourceItem."""
        cluster_response = eks_client.describe_cluster(name=cluster_name)
        cluster = cluster_response.get("cluster", {})

        status: str = cluster.get("status", "unknown")
        version: str = cluster.get("version", "unknown")
        platform_version: str = cluster.get("platformVersion", "unknown")

        return ResourceItem(
            resource_id=cluster_name,
            service="EKS",
            resource_type=f"k8s-{version}",
            region=region,
            state=status,
            tags={},
            created_at=None,
            utilization_metrics={},
            estimated_monthly_cost=EKS_CLUSTER_COST,
            last_activity=None,
        )
