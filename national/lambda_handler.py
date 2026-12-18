"""Authenticated Lambda Function URL adapter for stateless MCP requests."""

import hmac
import time

from mangum import Mangum

from national.mcp_server import ROOT, create_server

_token = ""
_expires = 0


def expected_token():
    global _token, _expires
    if time.monotonic() >= _expires:
        import boto3

        value = boto3.client("ssm").get_parameter(
            Name="/lawdiff/mcp/token", WithDecryption=True
        )["Parameter"]["Value"]
        if not value:
            raise RuntimeError("Missing MCP credential")
        _token = value
        _expires = time.monotonic() + 60
    return _token


def handler(event, context):
    headers = event["headers"]
    auth = headers.get("authorization", "")
    if not auth.startswith("Bearer ") or not hmac.compare_digest(
        auth[7:].encode(), expected_token().encode()
    ):
        return {"statusCode": 401, "headers": {"www-authenticate": "Bearer"}}
    if len(event.get("body") or "") > 65536:
        return {"statusCode": 413}
    headers.pop("authorization")
    headers["host"] = "127.0.0.1:8000"
    # Each Lambda invocation starts and stops its own ASGI lifespan.
    server = create_server(ROOT / "national.sqlite")
    return Mangum(server.streamable_http_app(), lifespan="on")(event, context)
