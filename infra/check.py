"""Exercise the Function URL adapter locally against the restored snapshot."""

import json
from unittest.mock import patch

from national.lambda_handler import handler


def request(auth):
    return handler(
        {
            "version": "2.0",
            "requestContext": {
                "domainName": "example.org",
                "http": {"path": "/mcp", "method": "POST", "sourceIp": "127.0.0.1"},
            },
            "headers": {
                "authorization": auth,
                "content-type": "application/json",
                "accept": "application/json, text/event-stream",
            },
            "body": json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}),
        },
        None,
    )


with patch("national.lambda_handler.expected_token", return_value="test"):
    assert request("")["statusCode"] == 401
    assert request("Bearer wrong")["statusCode"] == 401
    for _ in range(2):
        response = request("Bearer test")
        assert response["statusCode"] == 200, response
        assert len(json.loads(response["body"])["result"]["tools"]) == 4
