"""Unit tests for RDS scanner."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from src.models.resources import ResourceItem
from src.services.scanners.rds_scanner import RDSScanner, RDS_INSTANCE_COSTS


class TestRDSScanner:
    """Tests for RDSScanner."""

    def test_get_service_name(self):
        """get_service_name returns 'RDS'."""
        scanner = RDSScanner()
        assert scanner.get_service_name() == "RDS"

    def test_scan_empty_instances(self):
        """scan returns empty list when no DB instances exist."""
        scanner = RDSScanner()

        mock_rds = MagicMock()
        mock_rds.describe_db_instances.return_value = {"DBInstances": []}

        mock_cw = MagicMock()

        with patch("boto3.client") as mock_boto3:
            mock_boto3.side_effect = lambda service, **kwargs: (
                mock_rds if service == "rds" else mock_cw
            )
            result = scanner.scan("us-east-1")

        assert result == []

    def test_scan_single_available_instance(self):
        """scan returns a ResourceItem for an available instance with metrics."""
        scanner = RDSScanner()

        create_time = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        mock_rds = MagicMock()
        mock_rds.describe_db_instances.return_value = {
            "DBInstances": [
                {
                    "DBInstanceIdentifier": "my-database",
                    "DBInstanceClass": "db.r5.large",
                    "Engine": "postgres",
                    "DBInstanceStatus": "available",
                    "MultiAZ": True,
                    "InstanceCreateTime": create_time,
                }
            ]
        }

        mock_cw = MagicMock()
        mock_cw.get_metric_statistics.side_effect = [
            # CPUUtilization
            {"Datapoints": [{"Average": 25.3}]},
            # DatabaseConnections
            {"Datapoints": [{"Average": 42.0}]},
            # FreeStorageSpace
            {"Datapoints": [{"Average": 5368709120.0}]},
        ]

        with patch("boto3.client") as mock_boto3:
            mock_boto3.side_effect = lambda service, **kwargs: (
                mock_rds if service == "rds" else mock_cw
            )
            result = scanner.scan("us-east-1")

        assert len(result) == 1
        item = result[0]
        assert item.resource_id == "my-database"
        assert item.service == "RDS"
        assert item.resource_type == "db.r5.large"
        assert item.region == "us-east-1"
        assert item.state == "available"
        assert item.tags == {}
        assert item.created_at == create_time.isoformat()
        assert item.utilization_metrics == {
            "cpu_avg": 25.3,
            "connections_avg": 42.0,
            "free_storage_bytes": 5368709120.0,
        }
        assert item.estimated_monthly_cost == 172.80
        assert item.last_activity is None

    def test_scan_stopped_instance_no_metrics(self):
        """Stopped instances should not have CloudWatch metrics retrieved."""
        scanner = RDSScanner()

        mock_rds = MagicMock()
        mock_rds.describe_db_instances.return_value = {
            "DBInstances": [
                {
                    "DBInstanceIdentifier": "stopped-db",
                    "DBInstanceClass": "db.t3.micro",
                    "Engine": "mysql",
                    "DBInstanceStatus": "stopped",
                    "MultiAZ": False,
                    "InstanceCreateTime": datetime(
                        2023, 6, 1, tzinfo=timezone.utc
                    ),
                }
            ]
        }

        mock_cw = MagicMock()

        with patch("boto3.client") as mock_boto3:
            mock_boto3.side_effect = lambda service, **kwargs: (
                mock_rds if service == "rds" else mock_cw
            )
            result = scanner.scan("eu-west-1")

        assert len(result) == 1
        item = result[0]
        assert item.state == "stopped"
        assert item.utilization_metrics == {}
        # CloudWatch should not have been called for stopped instances
        mock_cw.get_metric_statistics.assert_not_called()

    def test_scan_handles_pagination(self):
        """scan handles pagination via Marker."""
        scanner = RDSScanner()

        mock_rds = MagicMock()
        mock_rds.describe_db_instances.side_effect = [
            {
                "DBInstances": [
                    {
                        "DBInstanceIdentifier": "db-page1",
                        "DBInstanceClass": "db.t3.small",
                        "Engine": "postgres",
                        "DBInstanceStatus": "stopped",
                        "MultiAZ": False,
                        "InstanceCreateTime": datetime(
                            2024, 1, 1, tzinfo=timezone.utc
                        ),
                    }
                ],
                "Marker": "marker123",
            },
            {
                "DBInstances": [
                    {
                        "DBInstanceIdentifier": "db-page2",
                        "DBInstanceClass": "db.m5.large",
                        "Engine": "mysql",
                        "DBInstanceStatus": "stopped",
                        "MultiAZ": True,
                        "InstanceCreateTime": datetime(
                            2024, 2, 1, tzinfo=timezone.utc
                        ),
                    }
                ],
            },
        ]

        mock_cw = MagicMock()

        with patch("boto3.client") as mock_boto3:
            mock_boto3.side_effect = lambda service, **kwargs: (
                mock_rds if service == "rds" else mock_cw
            )
            result = scanner.scan("us-west-2")

        assert len(result) == 2
        assert result[0].resource_id == "db-page1"
        assert result[1].resource_id == "db-page2"
        # Verify pagination was followed
        assert mock_rds.describe_db_instances.call_count == 2
        mock_rds.describe_db_instances.assert_any_call(Marker="marker123")

    def test_scan_metric_failure_skips_gracefully(self):
        """If CloudWatch metrics fail, the instance is still returned."""
        scanner = RDSScanner()

        mock_rds = MagicMock()
        mock_rds.describe_db_instances.return_value = {
            "DBInstances": [
                {
                    "DBInstanceIdentifier": "db-metrics-fail",
                    "DBInstanceClass": "db.t3.medium",
                    "Engine": "postgres",
                    "DBInstanceStatus": "available",
                    "MultiAZ": False,
                    "InstanceCreateTime": datetime(
                        2024, 1, 1, tzinfo=timezone.utc
                    ),
                }
            ]
        }

        mock_cw = MagicMock()
        mock_cw.get_metric_statistics.side_effect = Exception("CloudWatch API error")

        with patch("boto3.client") as mock_boto3:
            mock_boto3.side_effect = lambda service, **kwargs: (
                mock_rds if service == "rds" else mock_cw
            )
            result = scanner.scan("us-east-1")

        assert len(result) == 1
        item = result[0]
        assert item.resource_id == "db-metrics-fail"
        # Metrics should be empty since all CloudWatch calls failed
        assert item.utilization_metrics == {}

    def test_scan_unknown_instance_class_cost_is_zero(self):
        """Unknown instance classes default to 0.0 estimated cost."""
        scanner = RDSScanner()

        mock_rds = MagicMock()
        mock_rds.describe_db_instances.return_value = {
            "DBInstances": [
                {
                    "DBInstanceIdentifier": "db-custom",
                    "DBInstanceClass": "db.x2idn.16xlarge",
                    "Engine": "oracle-ee",
                    "DBInstanceStatus": "stopped",
                    "MultiAZ": True,
                    "InstanceCreateTime": datetime(
                        2024, 3, 1, tzinfo=timezone.utc
                    ),
                }
            ]
        }

        mock_cw = MagicMock()

        with patch("boto3.client") as mock_boto3:
            mock_boto3.side_effect = lambda service, **kwargs: (
                mock_rds if service == "rds" else mock_cw
            )
            result = scanner.scan("us-east-1")

        assert len(result) == 1
        assert result[0].estimated_monthly_cost == 0.0

    def test_rds_instance_costs_lookup(self):
        """RDS_INSTANCE_COSTS dict contains expected values."""
        assert RDS_INSTANCE_COSTS["db.t3.micro"] == 12.41
        assert RDS_INSTANCE_COSTS["db.r5.large"] == 172.80
        assert RDS_INSTANCE_COSTS["db.m5.xlarge"] == 248.20

    def test_scan_instance_processing_error_continues(self):
        """If processing one instance fails, others are still processed."""
        scanner = RDSScanner()

        mock_rds = MagicMock()
        mock_rds.describe_db_instances.return_value = {
            "DBInstances": [
                {
                    "DBInstanceIdentifier": "db-good",
                    "DBInstanceClass": "db.t3.small",
                    "Engine": "postgres",
                    "DBInstanceStatus": "stopped",
                    "MultiAZ": False,
                    "InstanceCreateTime": datetime(
                        2024, 1, 1, tzinfo=timezone.utc
                    ),
                },
                {
                    # Missing DBInstanceIdentifier will cause KeyError
                    "DBInstanceClass": "db.t3.medium",
                    "Engine": "mysql",
                    "DBInstanceStatus": "available",
                    "MultiAZ": False,
                },
            ]
        }

        mock_cw = MagicMock()
        mock_cw.get_metric_statistics.return_value = {"Datapoints": []}

        with patch("boto3.client") as mock_boto3:
            mock_boto3.side_effect = lambda service, **kwargs: (
                mock_rds if service == "rds" else mock_cw
            )
            result = scanner.scan("us-east-1")

        # Only the good instance should be in results
        assert len(result) == 1
        assert result[0].resource_id == "db-good"
