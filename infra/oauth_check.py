"""Run OAuth checks locally or against the deployment without following redirects."""

import base64
import hashlib
import secrets
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import httpx

CHATGPT = "https://chatgpt.com/connector_platform_oauth_redirect"
GOOGLE = "https://oauth-redirect.googleusercontent.com/r/lawdiff-test"


def exercise(client, callback, key):
    issuer = str(client.base_url).rstrip("/")
    resource = issuer + "/mcp"
    discovery = client.get("/.well-known/oauth-protected-resource/mcp").json()
    assert discovery["resource"] == resource
    server = client.get("/.well-known/oauth-authorization-server").json()
    assert server["issuer"] == issuer
    assert (
        client.post(
            "/register", json={"redirect_uris": ["https://example.org/callback"]}
        ).status_code
        == 400
    )
    registration = (
        client.post(
            "/register",
            json={
                "redirect_uris": [callback],
                "token_endpoint_auth_method": "none"
                if callback == CHATGPT
                else "client_secret_post",
            },
        )
        .raise_for_status()
        .json()
    )
    auth = {
        k: registration[k]
        for k in ("client_id", "client_secret")
        if registration.get(k)
    }
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    params = {
        "client_id": auth["client_id"],
        "state": secrets.token_urlsafe(48),
        "redirect_uri": callback,
        "resource": resource,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "response_type": "code",
        "scope": "mcp offline_access",
    }
    start = client.get("/authorize", params=params)
    assert start.status_code == 302, start.status_code
    location = start.headers["location"]
    assert location.startswith(issuer + "/consent?flow=")
    assert client.get(location).status_code == 200
    assert (
        client.post(
            location,
            data={"action": "allow", "key": "wrong"},
            headers={"Origin": issuer},
        ).status_code
        == 403
    )
    answer = client.post(
        location, data={"action": "allow", "key": key}, headers={"Origin": issuer}
    )
    assert answer.status_code == 303, answer.status_code
    assert answer.headers["location"].startswith(callback + "?")
    result = parse_qs(urlsplit(answer.headers["location"]).query)
    assert result["iss"] == [issuer] and result["state"] == [params["state"]]
    exchange = {
        **auth,
        "code": result["code"][0],
        "grant_type": "authorization_code",
        "resource": resource,
        "redirect_uri": callback,
        "code_verifier": verifier,
    }
    assert (
        client.post("/token", data={**exchange, "code_verifier": "wrong"}).status_code
        == 400
    )
    token = client.post("/token", data=exchange).raise_for_status().json()
    assert client.post("/token", data=exchange).status_code == 400
    refresh = {
        **auth,
        "refresh_token": token["refresh_token"],
        "grant_type": "refresh_token",
    }
    updated = client.post("/token", data=refresh).raise_for_status().json()
    assert client.post("/token", data=refresh).status_code == 400
    headers = {
        "Authorization": "Bearer " + updated["access_token"],
        "Accept": "application/json, text/event-stream",
    }
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    assert (
        len(client.post("/mcp", headers=headers, json=body).json()["result"]["tools"])
        == 4
    )
    for secret in (
        updated["access_token"],
        updated["refresh_token"],
        token["access_token"],
    ):
        assert client.post("/revoke", data={**auth, "token": secret}).status_code == 200
    assert client.post("/mcp", headers=headers, json=body).status_code == 401
    print("OK", urlsplit(callback).hostname)


def local():
    from national.lambda_handler import handler
    from national.oauth import digest, save

    class MemoryTable:
        def __init__(self):
            self.rows = {}

        def put_item(self, Item):
            self.rows[Item["id"]] = Item

        def get_item(self, Key, **kwargs):
            return {"Item": self.rows.get(Key["id"])}

        def delete_item(self, Key, **kwargs):
            return {"Attributes": self.rows.pop(Key["id"], None)}

    def call(req):
        event = {
            "version": "2.0",
            "headers": dict(req.headers),
            "body": req.content.decode(),
            "rawQueryString": req.url.query.decode(),
            "requestContext": {
                "domainName": req.url.host,
                "http": {
                    "method": req.method,
                    "path": req.url.path,
                    "sourceIp": "127.0.0.1",
                },
            },
        }
        res = handler(event, None)
        return httpx.Response(
            res["statusCode"], headers=res.get("headers"), content=res.get("body") or ""
        )

    with (
        patch("national.oauth.table", return_value=MemoryTable()),
        httpx.Client(
            base_url="https://example.org", transport=httpx.MockTransport(call)
        ) as client,
    ):
        save("user", digest("demo"), True, 600)
        for callback in (CHATGPT, GOOGLE):
            exercise(client, callback, "demo")


if __name__ == "__main__":
    local()
