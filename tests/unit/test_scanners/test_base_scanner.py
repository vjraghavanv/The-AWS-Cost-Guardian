"""Unit tests for BaseScanner abstract class."""

from __future__ import annotations

import pytest

from src.models.resources import ResourceItem
from src.services.scanners.base import BaseScanner


class TestBaseScanner:
    """Tests for BaseScanner ABC enforcement."""

    def test_cannot_instantiate_directly(self):
        """BaseScanner cannot be instantiated without implementing abstract methods."""
        with pytest.raises(TypeError):
            BaseScanner()

    def test_incomplete_subclass_missing_scan(self):
        """Subclass missing scan() cannot be instantiated."""

        class IncompleteScannerMissingScan(BaseScanner):
            def get_service_name(self) -> str:
                return "test"

        with pytest.raises(TypeError):
            IncompleteScannerMissingScan()

    def test_incomplete_subclass_missing_get_service_name(self):
        """Subclass missing get_service_name() cannot be instantiated."""

        class IncompleteScannerMissingName(BaseScanner):
            def scan(self, region: str) -> list[ResourceItem]:
                return []

        with pytest.raises(TypeError):
            IncompleteScannerMissingName()

    def test_concrete_subclass_can_be_instantiated(self):
        """A fully implemented subclass can be instantiated and used."""

        class ConcreteScanner(BaseScanner):
            def scan(self, region: str) -> list[ResourceItem]:
                return []

            def get_service_name(self) -> str:
                return "TestService"

        scanner = ConcreteScanner()
        assert scanner.get_service_name() == "TestService"
        assert scanner.scan("us-east-1") == []

    def test_scan_returns_resource_items(self):
        """scan() returns a list of ResourceItem instances."""

        item = ResourceItem(
            resource_id="i-123",
            service="EC2",
            resource_type="t3.micro",
            region="us-east-1",
            state="running",
            utilization_metrics={"cpu_avg": 5.0},
            estimated_monthly_cost=8.50,
        )

        class EC2Scanner(BaseScanner):
            def scan(self, region: str) -> list[ResourceItem]:
                return [item]

            def get_service_name(self) -> str:
                return "EC2"

        scanner = EC2Scanner()
        results = scanner.scan("us-east-1")
        assert len(results) == 1
        assert results[0].resource_id == "i-123"
        assert results[0].service == "EC2"

    def test_is_abstract_base_class(self):
        """BaseScanner is a proper ABC subclass."""
        from abc import ABC

        assert issubclass(BaseScanner, ABC)
