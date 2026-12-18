import os
import sys
import unittest
from unittest.mock import MagicMock, patch
from xml.etree.ElementTree import fromstring

from national import refresh_handler
from national.collect import api, inventory


class ScheduledRefreshTests(unittest.TestCase):
    def setUp(self):
        self.aws = MagicMock()
        self.enterContext(patch.dict(sys.modules, {"boto3": self.aws}))
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "LAW_EDITION_BUCKET": "example",
                },
            )
        )
        self.client = self.aws.client.return_value

    def test_credential_removed_on_error(self):
        self.client.get_parameter.return_value = {"Parameter": {"Value": "test"}}
        with (
            patch.object(refresh_handler, "refresh", side_effect=ValueError("blocked")),
            self.assertRaises(ValueError),
        ):
            refresh_handler.handler({}, None)
        self.assertNotIn("LAW_OC", os.environ)

    def test_source_rejection_does_not_echo_credentials(self):
        root = fromstring(
            "<Response><msg>서버 IP를 등록해 주세요. private-value</msg></Response>"
        )
        with (
            patch("national.collect.api", return_value=root),
            self.assertRaisesRegex(ValueError, "IP/domain") as error,
        ):
            inventory()
        self.assertNotIn("private-value", str(error.exception))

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
