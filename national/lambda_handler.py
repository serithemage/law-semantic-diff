"""Authenticated Lambda Function URL adapter for stateless MCP requests."""

import hmac
import time

from mangum import Mangum

from national.mcp_server import ROOT, create_server
from national.oauth import RESOURCE, Provider, dispatch, read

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
    request = event["requestContext"]
    issuer = "https://" + request["domainName"]
    provider = Provider(issuer)
    if len(event.get("body") or "") > 65536:
        return {"statusCode": 413}
    if request["http"]["path"] != "/mcp":
        return dispatch(provider, event, context)
    scheme, _, token = headers.get("authorization", "").partition(" ")
    allowed = False
    if scheme.lower() == "bearer" and token:
        if token.startswith("ld_"):
            grant = read("access", token)
            allowed = bool(
                grant
                and grant["resource"] == provider.resource
                and "mcp" in grant["scopes"]
                and read("user", grant["subject"])
            )
        else:
            allowed = hmac.compare_digest(token.encode(), expected_token().encode())
    if not allowed:
        return {
            "statusCode": 401,
            "headers": {
                "www-authenticate": f'Bearer resource_metadata="{issuer}{RESOURCE}/mcp", scope="mcp"'
            },
        }
    headers.pop("authorization")
    headers["host"] = "127.0.0.1:8000"
    # Each Lambda invocation starts and stops its own ASGI lifespan.
    server = create_server(ROOT / "national.sqlite")
    return Mangum(server.streamable_http_app(), lifespan="on")(event, context)
