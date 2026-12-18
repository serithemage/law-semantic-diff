import os
import sys
import unittest
from unittest.mock import MagicMock, patch

from infra.egress import controller
from national import refresh_handler
from national.collect import api


class ScheduledRefreshTests(unittest.TestCase):
    def setUp(self):
        self.aws = MagicMock()
        self.enterContext(patch.dict(sys.modules, {"boto3": self.aws}))
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "LAW_EDITION_BUCKET": "example",
                    "SUBNET": "collector-public",
                    "TABLE": "private",
                    "ALLOCATION": "fixed-ip",
                },
            )
        )
        self.client = self.aws.client.return_value

    def test_nat_open_reuse_close(self):
        self.client.describe_nat_gateways.return_value = {"NatGateways": []}
        gateway = {"NatGatewayId": "test-nat"}
        self.client.create_nat_gateway.return_value = {"NatGateway": gateway}
        self.client.describe_route_tables.return_value = {
            "RouteTables": [{"Routes": []}]
        }
        self.assertEqual(controller.handler({"action": "open"}, None), "test-nat")
        self.client.create_route.assert_called_once_with(
            RouteTableId="private",
            DestinationCidrBlock="0.0.0.0/0",
            NatGatewayId="test-nat",
        )
        self.client.describe_nat_gateways.return_value = {"NatGateways": [gateway]}
        self.client.describe_route_tables.return_value = {
            "RouteTables": [{"Routes": [{"DestinationCidrBlock": "0.0.0.0/0"}]}]
        }
        controller.handler({"action": "open"}, None)
        self.client.create_nat_gateway.assert_called_once()
        self.client.replace_route.assert_called_once()
        self.assertEqual(controller.handler({"action": "close"}, None), 1)
        self.client.delete_nat_gateway.assert_called_once_with(NatGatewayId="test-nat")

    def test_credential_removed_on_error(self):
        self.client.get_parameter.return_value = {"Parameter": {"Value": "test"}}
        with (
            patch.object(refresh_handler, "refresh", side_effect=ValueError("blocked")),
            self.assertRaises(ValueError),
        ):
            refresh_handler.handler({}, None)
        self.assertNotIn("LAW_OC", os.environ)

    def test_lambda_native_https(self):
        with (
            patch.dict(
                os.environ, {"AWS_LAMBDA_FUNCTION_NAME": "sample", "LAW_OC": "test"}
            ),
            patch("national.collect.HTTPSConnection") as connect,
        ):
            response = connect.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = (
                b"<LawSearch><totalCnt>1</totalCnt></LawSearch>"
            )
            self.assertEqual(api("lawSearch", page=1).findtext("totalCnt"), "1")
            connect.return_value.close.assert_called_once()
