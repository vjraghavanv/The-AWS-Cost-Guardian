"""Unit tests for EC2 scanner."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from src.models.resources import ResourceItem
from src.services.scanners.ec2_scanner import EC2Scanner, INSTANCE_COSTS


class TestEC2Scanner:
    """Tests for EC2Scanner."""

    def test_get_service_name(self):
        """get_service_name returns 'EC2'."""
        scanner = EC2Scanner()
        assert scanner.get_service_name() == "EC2"

    def test_scan_empty_reservations(self):
        """scan returns empty list when no instances exist."""
        scanner = EC2Scanner()

        mock_ec2 = MagicMock()
        mock_ec2.describe_instances.return_value = {"Reservations": []}

        mock_cw = MagicMock()

        with patch("boto3.client") as mock_boto3:
            mock_boto3.side_effect = lambda service, **kwargs: (
                mock_ec2 if service == "ec2" else mock_cw
            )
            result = scanner.scan("us-east-1")

        assert result == []

    def test_scan_single_running_instance(self):
        """scan returns a ResourceItem for a running instance with metrics."""
        scanner = EC2Scanner()

        launch_time = datetime(2024, 1, 15, 10, 0, 0, tzinfo=timezone.utc)
        mock_ec2 = MagicMock()
        mock_ec2.describe_instances.return_value = {
            "Reservations": [
                {
                    "Instances": [
                        {
                            "InstanceId": "i-1234567890abcdef0",
                            "InstanceType": "t3.medium",
                            "State": {"Name": "running"},
                            "Tags": [
                                {"Key": "Name", "Value": "web-server"},
                                {"Key": "Env", "Value": "prod"},
                            ],
                            "LaunchTime": launch_time,
                        }
                    ]
                }
            ]
        }

        mock_cw = MagicMock()
        mock_cw.get_metric_statistics.side_effect = [
            # CPUUtilization
            {"Datapoints": [{"Average": 15.5}]},
            # NetworkIn
            {"Datapoints": [{"Sum": 1024000.0}]},
            # NetworkOut
            {"Datapoints": [{"Sum": 512000.0}]},
        ]

        with patch("boto3.client") as mock_boto3:
            mock_boto3.side_effect = lambda service, **kwargs: (
                mock_ec2 if service == "ec2" else mock_cw
            )
            result = scanner.scan("us-east-1")

        assert len(result) == 1
        item = result[0]
        assert item.resource_id == "i-1234567890abcdef0"
        assert item.service == "EC2"
        assert item.resource_type == "t3.medium"
        assert item.region == "us-east-1"
        assert item.state == "running"
        assert item.tags == {"Name": "web-server", "Env": "prod"}
        assert item.created_at == launch_time.isoformat()
        assert item.utilization_metrics == {
            "cpu_avg": 15.5,
            "network_in_bytes": 1024000.0,
            "network_out_bytes": 512000.0,
        }
        assert item.estimated_monthly_cost == 30.37
        assert item.last_activity is None

    def test_scan_stopped_instance_no_metrics(self):
        """Stopped instances should not have CloudWatch metrics retrieved."""
        scanner = EC2Scanner()

        mock_ec2 = MagicMock()
        mock_ec2.describe_instances.return_value = {
            "Reservations": [
                {
                    "Instances": [
                        {
                            "InstanceId": "i-stopped123",
                            "InstanceType": "t2.micro",
                            "State": {"Name": "stopped"},
                            "Tags": [],
                            "LaunchTime": datetime(
                                2023, 6, 1, tzinfo=timezone.utc
                            ),
                        }
                    ]
                }
            ]
        }

        mock_cw = MagicMock()

        with patch("boto3.client") as mock_boto3:
            mock_boto3.side_effect = lambda service, **kwargs: (
                mock_ec2 if service == "ec2" else mock_cw
            )
            result = scanner.scan("eu-west-1")

        assert len(result) == 1
        item = result[0]
        assert item.state == "stopped"
        assert item.utilization_metrics == {}
        # CloudWatch should not have been called for stopped instances
        mock_cw.get_metric_statistics.assert_not_called()

    def test_scan_handles_pagination(self):
        """scan handles pagination via NextToken."""
        scanner = EC2Scanner()

        mock_ec2 = MagicMock()
        mock_ec2.describe_instances.side_effect = [
            {
                "Reservations": [
                    {
                        "Instances": [
                            {
                                "InstanceId": "i-page1",
                                "InstanceType": "t3.micro",
                                "State": {"Name": "stopped"},
                                "Tags": [],
                                "LaunchTime": datetime(
                                    2024, 1, 1, tzinfo=timezone.utc
                                ),
                            }
                        ]
                    }
                ],
                "NextToken": "token123",
            },
            {
                "Reservations": [
                    {
                        "Instances": [
                            {
                                "InstanceId": "i-page2",
                                "InstanceType": "m5.large",
                                "State": {"Name": "stopped"},
                                "Tags": [],
                                "LaunchTime": datetime(
                                    2024, 2, 1, tzinfo=timezone.utc
                                ),
                            }
                        ]
                    }
                ],
            },
        ]

        mock_cw = MagicMock()

        with patch("boto3.client") as mock_boto3:
            mock_boto3.side_effect = lambda service, **kwargs: (
                mock_ec2 if service == "ec2" else mock_cw
            )
            result = scanner.scan("us-west-2")

        assert len(result) == 2
        assert result[0].resource_id == "i-page1"
        assert result[1].resource_id == "i-page2"
        # Verify pagination was followed
        assert mock_ec2.describe_instances.call_count == 2
        mock_ec2.describe_instances.assert_any_call(NextToken="token123")

    def test_scan_instance_metric_failure_skips_gracefully(self):
        """If CloudWatch metrics fail for one instance, other instances still get processed."""
        scanner = EC2Scanner()

        mock_ec2 = MagicMock()
        mock_ec2.describe_instances.return_value = {
            "Reservations": [
                {
                    "Instances": [
                        {
                            "InstanceId": "i-good",
                            "InstanceType": "t3.small",
                            "State": {"Name": "running"},
                            "Tags": [],
                            "LaunchTime": datetime(
                                2024, 1, 1, tzinfo=timezone.utc
                            ),
                        },
                        {
                            "InstanceId": "i-bad",
                            "InstanceType": "t3.small",
                            "State": {"Name": "running"},
                            "Tags": [],
                            "LaunchTime": datetime(
                                2024, 1, 2, tzinfo=timezone.utc
                            ),
                        },
                    ]
                }
            ]
        }

        call_count = {"value": 0}

        def mock_get_metrics(**kwargs):
            call_count["value"] += 1
            instance_dim = kwargs.get("Dimensions", [{}])[0].get("Value", "")
            if instance_dim == "i-bad":
                raise Exception("CloudWatch API error")
            return {"Datapoints": [{"Average": 10.0, "Sum": 500.0}]}

        mock_cw = MagicMock()
        mock_cw.get_metric_statistics.side_effect = mock_get_metrics

        with patch("boto3.client") as mock_boto3:
            mock_boto3.side_effect = lambda service, **kwargs: (
                mock_ec2 if service == "ec2" else mock_cw
            )
            result = scanner.scan("us-east-1")

        # Both instances should be returned, even if metrics failed for one
        assert len(result) == 2
        good_item = next(r for r in result if r.resource_id == "i-good")
        bad_item = next(r for r in result if r.resource_id == "i-bad")
        assert good_item.utilization_metrics != {}
        # The bad instance still has partial metrics (cpu_avg succeeded before error)
        # or empty metrics depending on which call failed
        assert isinstance(bad_item.utilization_metrics, dict)

    def test_scan_unknown_instance_type_cost_is_zero(self):
        """Unknown instance types default to 0.0 estimated cost."""
        scanner = EC2Scanner()

        mock_ec2 = MagicMock()
        mock_ec2.describe_instances.return_value = {
            "Reservations": [
                {
                    "Instances": [
                        {
                            "InstanceId": "i-custom",
                            "InstanceType": "x2idn.16xlarge",
                            "State": {"Name": "stopped"},
                            "Tags": [],
                            "LaunchTime": datetime(
                                2024, 3, 1, tzinfo=timezone.utc
                            ),
                        }
                    ]
                }
            ]
        }

        mock_cw = MagicMock()

        with patch("boto3.client") as mock_boto3:
            mock_boto3.side_effect = lambda service, **kwargs: (
                mock_ec2 if service == "ec2" else mock_cw
            )
            result = scanner.scan("us-east-1")

        assert len(result) == 1
        assert result[0].estimated_monthly_cost == 0.0

    def test_scan_instance_no_tags(self):
        """Instances without tags get an empty tags dict."""
        scanner = EC2Scanner()

        mock_ec2 = MagicMock()
        mock_ec2.describe_instances.return_value = {
            "Reservations": [
                {
                    "Instances": [
                        {
                            "InstanceId": "i-notags",
                            "InstanceType": "t3.micro",
                            "State": {"Name": "running"},
                            "LaunchTime": datetime(
                                2024, 1, 1, tzinfo=timezone.utc
                            ),
                        }
                    ]
                }
            ]
        }

        mock_cw = MagicMock()
        mock_cw.get_metric_statistics.return_value = {"Datapoints": []}

        with patch("boto3.client") as mock_boto3:
            mock_boto3.side_effect = lambda service, **kwargs: (
                mock_ec2 if service == "ec2" else mock_cw
            )
            result = scanner.scan("us-east-1")

        assert len(result) == 1
        assert result[0].tags == {}

    def test_instance_costs_lookup(self):
        """INSTANCE_COSTS dict contains expected values."""
        assert INSTANCE_COSTS["t3.medium"] == 30.37
        assert INSTANCE_COSTS["m5.large"] == 70.08
        assert INSTANCE_COSTS["r5.xlarge"] == 183.96
