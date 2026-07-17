"""Abstract base class for all service scanners."""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.models.resources import ResourceItem


class BaseScanner(ABC):
    """Base class that all service scanners must implement."""

    @abstractmethod
    def scan(self, region: str) -> list[ResourceItem]:
        """Scan a single service in a single region. Returns list of ResourceItems."""
        ...

    @abstractmethod
    def get_service_name(self) -> str:
        """Return the AWS service name for logging."""
        ...
