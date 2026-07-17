"""Scanner orchestrator for AWS Cost Guardian.

Coordinates all service scanners across all configured regions,
aggregating results into a single ResourceInventory.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from src.models.exceptions import ScannerError
from src.models.resources import ResourceInventory
from src.models.settings import Settings
from src.services.scanners import (
    CloudWatchLogsScanner,
    EBSScanner,
    EC2Scanner,
    EIPScanner,
    EKSScanner,
    LambdaScanner,
    LoadBalancerScanner,
    NATGatewayScanner,
    RDSScanner,
    S3Scanner,
    SageMakerScanner,
)
from src.services.scanners.base import BaseScanner

logger = logging.getLogger(__name__)


def scan_all_services(settings: Settings) -> ResourceInventory:
    """Scan all configured services across all configured regions.

    Skips failing services, logs errors, continues with remaining.
    Returns aggregated ResourceInventory.

    Args:
        settings: Application settings containing regions and thresholds.

    Returns:
        ResourceInventory with all collected resource items.
    """
    scanners: list[BaseScanner] = [
        EC2Scanner(),
        RDSScanner(),
        EBSScanner(),
        EIPScanner(),
        NATGatewayScanner(),
        LoadBalancerScanner(),
        EKSScanner(),
        LambdaScanner(),
        S3Scanner(s3_size_threshold_gb=settings.s3_size_threshold_gb),
        CloudWatchLogsScanner(),
        SageMakerScanner(),
    ]

    items = []
    services_scanned: set[str] = set()
    services_failed: set[str] = set()

    for region in settings.regions:
        for scanner in scanners:
            service_name = scanner.get_service_name()
            try:
                logger.info(
                    "Scanning service %s in region %s", service_name, region
                )
                results = scanner.scan(region)
                items.extend(results)
                services_scanned.add(service_name)
            except ScannerError as exc:
                logger.error(
                    "ScannerError for service %s in region %s: %s",
                    service_name,
                    region,
                    str(exc),
                )
                services_failed.add(service_name)
            except Exception as exc:
                logger.error(
                    "Unexpected error scanning service %s in region %s: %s",
                    service_name,
                    region,
                    str(exc),
                    exc_info=True,
                )
                services_failed.add(service_name)

    total_estimated_monthly_cost = sum(
        item.estimated_monthly_cost for item in items
    )

    return ResourceInventory(
        scan_timestamp=datetime.now(timezone.utc).isoformat(),
        regions_scanned=settings.regions,
        services_scanned=sorted(services_scanned),
        services_failed=sorted(services_failed),
        items=items,
        total_estimated_monthly_cost=total_estimated_monthly_cost,
    )
