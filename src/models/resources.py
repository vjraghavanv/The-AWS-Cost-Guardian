"""Data models for AWS resource inventory."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class ResourceItem:
    """Represents a single AWS resource with its metadata and utilization metrics."""

    resource_id: str
    service: str  # e.g., "EC2", "RDS", "EBS"
    resource_type: str  # e.g., "t3.medium", "gp3", "db.r5.large"
    region: str
    state: str  # e.g., "running", "stopped", "available"
    utilization_metrics: dict[str, float]  # e.g., {"cpu_avg": 2.3, "network_in": 0.0}
    estimated_monthly_cost: float
    tags: dict[str, str] = field(default_factory=dict)
    created_at: str | None = None  # ISO 8601
    last_activity: str | None = None  # ISO 8601

    def to_dict(self) -> dict:
        """Serialize to a dictionary suitable for JSON encoding."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> ResourceItem:
        """Deserialize from a dictionary."""
        return cls(
            resource_id=data["resource_id"],
            service=data["service"],
            resource_type=data["resource_type"],
            region=data["region"],
            state=data["state"],
            utilization_metrics=data["utilization_metrics"],
            estimated_monthly_cost=data["estimated_monthly_cost"],
            tags=data.get("tags", {}),
            created_at=data.get("created_at"),
            last_activity=data.get("last_activity"),
        )


@dataclass
class ResourceInventory:
    """Aggregated inventory of scanned AWS resources."""

    scan_timestamp: str  # ISO 8601
    regions_scanned: list[str]
    services_scanned: list[str]
    services_failed: list[str]
    items: list[ResourceItem]
    total_estimated_monthly_cost: float

    def to_dict(self) -> dict:
        """Serialize to a dictionary suitable for JSON encoding."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> ResourceInventory:
        """Deserialize from a dictionary."""
        items = [ResourceItem.from_dict(item) for item in data.get("items", [])]
        return cls(
            scan_timestamp=data["scan_timestamp"],
            regions_scanned=data["regions_scanned"],
            services_scanned=data["services_scanned"],
            services_failed=data["services_failed"],
            items=items,
            total_estimated_monthly_cost=data["total_estimated_monthly_cost"],
        )
