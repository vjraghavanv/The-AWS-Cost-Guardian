"""Unit tests for the scanner orchestrator."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.models.exceptions import ScannerError
from src.models.resources import ResourceInventory, ResourceItem
from src.models.settings import Settings
from src.services.scanner import scan_all_services


@pytest.fixture
def settings() -> Settings:
    """Create a test Settings object."""
    return Settings(
        regions=["us-east-1"],
        recipient_emails=["test@example.com"],
        sender_email="sender@example.com",
        sns_topic_arn="arn:aws:sns:us-east-1:123456789012:alerts",
        s3_size_threshold_gb=1.0,
        lambda_timeout_seconds=900,
    )


def _make_resource_item(service: str, region: str) -> ResourceItem:
    """Helper to create a ResourceItem."""
    return ResourceItem(
        resource_id=f"{service}-001",
        service=service,
        resource_type="test-type",
        region=region,
        state="running",
        utilization_metrics={"cpu_avg": 5.0},
        estimated_monthly_cost=10.0,
        tags={},
    )


class TestScanAllServices:
    """Tests for scan_all_services function."""

    @patch("src.services.scanner.EC2Scanner")
    @patch("src.services.scanner.RDSScanner")
    @patch("src.services.scanner.EBSScanner")
    @patch("src.services.scanner.EIPScanner")
    @patch("src.services.scanner.NATGatewayScanner")
    @patch("src.services.scanner.LoadBalancerScanner")
    @patch("src.services.scanner.EKSScanner")
    @patch("src.services.scanner.LambdaScanner")
    @patch("src.services.scanner.S3Scanner")
    @patch("src.services.scanner.CloudWatchLogsScanner")
    @patch("src.services.scanner.SageMakerScanner")
    def test_all_scanners_invoked(
        self,
        mock_sagemaker,
        mock_cwlogs,
        mock_s3,
        mock_lambda,
        mock_eks,
        mock_lb,
        mock_nat,
        mock_eip,
        mock_ebs,
        mock_rds,
        mock_ec2,
        settings,
    ):
        """All 11 scanners are invoked for each region."""
        # Configure each mock scanner instance
        scanner_mocks = [
            mock_ec2, mock_rds, mock_ebs, mock_eip, mock_nat,
            mock_lb, mock_eks, mock_lambda, mock_s3, mock_cwlogs,
            mock_sagemaker,
        ]
        for mock_cls in scanner_mocks:
            instance = MagicMock()
            instance.scan.return_value = []
            instance.get_service_name.return_value = mock_cls._mock_name or "Test"
            mock_cls.return_value = instance

        result = scan_all_services(settings)

        assert isinstance(result, ResourceInventory)
        assert result.regions_scanned == ["us-east-1"]
        # Each scanner should have had scan called once (1 region)
        for mock_cls in scanner_mocks:
            mock_cls.return_value.scan.assert_called_once_with("us-east-1")



    @patch("src.services.scanner.EC2Scanner")
    @patch("src.services.scanner.RDSScanner")
    @patch("src.services.scanner.EBSScanner")
    @patch("src.services.scanner.EIPScanner")
    @patch("src.services.scanner.NATGatewayScanner")
    @patch("src.services.scanner.LoadBalancerScanner")
    @patch("src.services.scanner.EKSScanner")
    @patch("src.services.scanner.LambdaScanner")
    @patch("src.services.scanner.S3Scanner")
    @patch("src.services.scanner.CloudWatchLogsScanner")
    @patch("src.services.scanner.SageMakerScanner")
    def test_scanner_failure_does_not_block_others(
        self,
        mock_sagemaker,
        mock_cwlogs,
        mock_s3,
        mock_lambda,
        mock_eks,
        mock_lb,
        mock_nat,
        mock_eip,
        mock_ebs,
        mock_rds,
        mock_ec2,
        settings,
    ):
        """A failing scanner does not prevent other scanners from running."""
        # EC2 scanner raises ScannerError
        ec2_instance = MagicMock()
        ec2_instance.get_service_name.return_value = "EC2"
        ec2_instance.scan.side_effect = ScannerError(
            "API throttled", service="EC2", region="us-east-1"
        )
        mock_ec2.return_value = ec2_instance

        # RDS scanner succeeds
        rds_instance = MagicMock()
        rds_instance.get_service_name.return_value = "RDS"
        rds_instance.scan.return_value = [_make_resource_item("RDS", "us-east-1")]
        mock_rds.return_value = rds_instance

        # All other scanners return empty
        other_mocks = [
            mock_ebs, mock_eip, mock_nat, mock_lb,
            mock_eks, mock_lambda, mock_s3, mock_cwlogs, mock_sagemaker,
        ]
        for mock_cls in other_mocks:
            instance = MagicMock()
            instance.get_service_name.return_value = "OtherService"
            instance.scan.return_value = []
            mock_cls.return_value = instance

        result = scan_all_services(settings)

        assert "EC2" in result.services_failed
        assert "RDS" in result.services_scanned
        assert len(result.items) == 1
        assert result.items[0].service == "RDS"

    @patch("src.services.scanner.EC2Scanner")
    @patch("src.services.scanner.RDSScanner")
    @patch("src.services.scanner.EBSScanner")
    @patch("src.services.scanner.EIPScanner")
    @patch("src.services.scanner.NATGatewayScanner")
    @patch("src.services.scanner.LoadBalancerScanner")
    @patch("src.services.scanner.EKSScanner")
    @patch("src.services.scanner.LambdaScanner")
    @patch("src.services.scanner.S3Scanner")
    @patch("src.services.scanner.CloudWatchLogsScanner")
    @patch("src.services.scanner.SageMakerScanner")
    def test_total_cost_calculated(
        self,
        mock_sagemaker,
        mock_cwlogs,
        mock_s3,
        mock_lambda,
        mock_eks,
        mock_lb,
        mock_nat,
        mock_eip,
        mock_ebs,
        mock_rds,
        mock_ec2,
        settings,
    ):
        """Total estimated monthly cost is the sum of all items."""
        ec2_instance = MagicMock()
        ec2_instance.get_service_name.return_value = "EC2"
        ec2_instance.scan.return_value = [
            _make_resource_item("EC2", "us-east-1"),  # cost=10.0
        ]
        mock_ec2.return_value = ec2_instance

        rds_instance = MagicMock()
        rds_instance.get_service_name.return_value = "RDS"
        rds_instance.scan.return_value = [
            _make_resource_item("RDS", "us-east-1"),  # cost=10.0
        ]
        mock_rds.return_value = rds_instance

        # All other scanners return empty
        other_mocks = [
            mock_ebs, mock_eip, mock_nat, mock_lb,
            mock_eks, mock_lambda, mock_s3, mock_cwlogs, mock_sagemaker,
        ]
        for mock_cls in other_mocks:
            instance = MagicMock()
            instance.get_service_name.return_value = "OtherService"
            instance.scan.return_value = []
            mock_cls.return_value = instance

        result = scan_all_services(settings)

        assert result.total_estimated_monthly_cost == 20.0

    @patch("src.services.scanner.EC2Scanner")
    @patch("src.services.scanner.RDSScanner")
    @patch("src.services.scanner.EBSScanner")
    @patch("src.services.scanner.EIPScanner")
    @patch("src.services.scanner.NATGatewayScanner")
    @patch("src.services.scanner.LoadBalancerScanner")
    @patch("src.services.scanner.EKSScanner")
    @patch("src.services.scanner.LambdaScanner")
    @patch("src.services.scanner.S3Scanner")
    @patch("src.services.scanner.CloudWatchLogsScanner")
    @patch("src.services.scanner.SageMakerScanner")
    def test_multiple_regions_scanned(
        self,
        mock_sagemaker,
        mock_cwlogs,
        mock_s3,
        mock_lambda,
        mock_eks,
        mock_lb,
        mock_nat,
        mock_eip,
        mock_ebs,
        mock_rds,
        mock_ec2,
    ):
        """Each scanner is invoked once per region."""
        settings = Settings(
            regions=["us-east-1", "eu-west-1"],
            recipient_emails=["test@example.com"],
            sender_email="sender@example.com",
            sns_topic_arn="arn:aws:sns:us-east-1:123456789012:alerts",
            s3_size_threshold_gb=1.0,
            lambda_timeout_seconds=900,
        )

        all_mocks = [
            mock_ec2, mock_rds, mock_ebs, mock_eip, mock_nat,
            mock_lb, mock_eks, mock_lambda, mock_s3, mock_cwlogs,
            mock_sagemaker,
        ]
        for mock_cls in all_mocks:
            instance = MagicMock()
            instance.get_service_name.return_value = "TestService"
            instance.scan.return_value = []
            mock_cls.return_value = instance

        result = scan_all_services(settings)

        assert result.regions_scanned == ["us-east-1", "eu-west-1"]
        # Each scanner should be called twice (once per region)
        for mock_cls in all_mocks:
            assert mock_cls.return_value.scan.call_count == 2

    @patch("src.services.scanner.EC2Scanner")
    @patch("src.services.scanner.RDSScanner")
    @patch("src.services.scanner.EBSScanner")
    @patch("src.services.scanner.EIPScanner")
    @patch("src.services.scanner.NATGatewayScanner")
    @patch("src.services.scanner.LoadBalancerScanner")
    @patch("src.services.scanner.EKSScanner")
    @patch("src.services.scanner.LambdaScanner")
    @patch("src.services.scanner.S3Scanner")
    @patch("src.services.scanner.CloudWatchLogsScanner")
    @patch("src.services.scanner.SageMakerScanner")
    def test_generic_exception_caught(
        self,
        mock_sagemaker,
        mock_cwlogs,
        mock_s3,
        mock_lambda,
        mock_eks,
        mock_lb,
        mock_nat,
        mock_eip,
        mock_ebs,
        mock_rds,
        mock_ec2,
        settings,
    ):
        """Generic exceptions are caught and logged without crashing."""
        ec2_instance = MagicMock()
        ec2_instance.get_service_name.return_value = "EC2"
        ec2_instance.scan.side_effect = RuntimeError("Unexpected failure")
        mock_ec2.return_value = ec2_instance

        # All other scanners return empty
        other_mocks = [
            mock_rds, mock_ebs, mock_eip, mock_nat, mock_lb,
            mock_eks, mock_lambda, mock_s3, mock_cwlogs, mock_sagemaker,
        ]
        for mock_cls in other_mocks:
            instance = MagicMock()
            instance.get_service_name.return_value = "OtherService"
            instance.scan.return_value = []
            mock_cls.return_value = instance

        result = scan_all_services(settings)

        assert "EC2" in result.services_failed
        assert isinstance(result, ResourceInventory)

    @patch("src.services.scanner.EC2Scanner")
    @patch("src.services.scanner.RDSScanner")
    @patch("src.services.scanner.EBSScanner")
    @patch("src.services.scanner.EIPScanner")
    @patch("src.services.scanner.NATGatewayScanner")
    @patch("src.services.scanner.LoadBalancerScanner")
    @patch("src.services.scanner.EKSScanner")
    @patch("src.services.scanner.LambdaScanner")
    @patch("src.services.scanner.S3Scanner")
    @patch("src.services.scanner.CloudWatchLogsScanner")
    @patch("src.services.scanner.SageMakerScanner")
    def test_s3_scanner_receives_threshold(
        self,
        mock_sagemaker,
        mock_cwlogs,
        mock_s3,
        mock_lambda,
        mock_eks,
        mock_lb,
        mock_nat,
        mock_eip,
        mock_ebs,
        mock_rds,
        mock_ec2,
        settings,
    ):
        """S3Scanner is initialized with s3_size_threshold_gb from settings."""
        # Configure all mocks
        all_mocks = [
            mock_ec2, mock_rds, mock_ebs, mock_eip, mock_nat,
            mock_lb, mock_eks, mock_lambda, mock_s3, mock_cwlogs,
            mock_sagemaker,
        ]
        for mock_cls in all_mocks:
            instance = MagicMock()
            instance.get_service_name.return_value = "TestService"
            instance.scan.return_value = []
            mock_cls.return_value = instance

        settings.s3_size_threshold_gb = 5.0
        scan_all_services(settings)

        mock_s3.assert_called_once_with(s3_size_threshold_gb=5.0)

    @patch("src.services.scanner.EC2Scanner")
    @patch("src.services.scanner.RDSScanner")
    @patch("src.services.scanner.EBSScanner")
    @patch("src.services.scanner.EIPScanner")
    @patch("src.services.scanner.NATGatewayScanner")
    @patch("src.services.scanner.LoadBalancerScanner")
    @patch("src.services.scanner.EKSScanner")
    @patch("src.services.scanner.LambdaScanner")
    @patch("src.services.scanner.S3Scanner")
    @patch("src.services.scanner.CloudWatchLogsScanner")
    @patch("src.services.scanner.SageMakerScanner")
    def test_scan_timestamp_is_iso8601(
        self,
        mock_sagemaker,
        mock_cwlogs,
        mock_s3,
        mock_lambda,
        mock_eks,
        mock_lb,
        mock_nat,
        mock_eip,
        mock_ebs,
        mock_rds,
        mock_ec2,
        settings,
    ):
        """scan_timestamp is a valid ISO 8601 string."""
        from datetime import datetime

        all_mocks = [
            mock_ec2, mock_rds, mock_ebs, mock_eip, mock_nat,
            mock_lb, mock_eks, mock_lambda, mock_s3, mock_cwlogs,
            mock_sagemaker,
        ]
        for mock_cls in all_mocks:
            instance = MagicMock()
            instance.get_service_name.return_value = "TestService"
            instance.scan.return_value = []
            mock_cls.return_value = instance

        result = scan_all_services(settings)

        # Should be parseable as ISO 8601
        parsed = datetime.fromisoformat(result.scan_timestamp)
        assert parsed is not None
