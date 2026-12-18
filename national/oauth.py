"""OAuth authorization code flow for the hosted read-only MCP service."""

import hashlib
import json
import os
import re
import secrets
import time
from functools import cache
from html import escape
from urllib.parse import urlencode

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
)
from mcp.server.auth.routes import create_auth_routes
from mcp.server.auth.settings import ClientRegistrationOptions, RevocationOptions
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyHttpUrl
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.routing import Route, Router

SCOPES = ["mcp", "offline_access"]
RESOURCE = "/.well-known/oauth-protected-resource"
CALLBACK = re.compile(
    r"https://(?:chatgpt\.com/(?:connector_platform_oauth_redirect|connector/oauth/[\w-]+)"
    r"|oauth-redirect(?:-sandbox)?\.googleusercontent\.com/[ra]/[\w.-]+)"
)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


@cache
def table():
    import boto3

    return boto3.resource("dynamodb").Table(os.environ["OAUTH_TABLE"])


def save(kind, key, data, seconds):
    table().put_item(
        Item={
            "id": kind + ":" + digest(key),
            "data": json.dumps(data),
            "expires": int(time.time()) + seconds,
        }
    )


def read(kind, key, consume=False):
    index = {"id": kind + ":" + digest(key)}
    if consume:
        row = table().delete_item(Key=index, ReturnValues="ALL_OLD").get("Attributes")
    else:
        row = table().get_item(Key=index, ConsistentRead=True).get("Item")
    if row and row["expires"] > time.time():
        return json.loads(row["data"])
    return None


class Provider:
    def __init__(self, issuer):
        self.issuer = issuer
        self.resource = issuer + "/mcp"

    async def register_client(self, client_info):
        redirects = client_info.redirect_uris
        if not redirects or not all(CALLBACK.fullmatch(str(url)) for url in redirects):
            raise RegistrationError("invalid_redirect_uri", "Unsupported callback")
        if client_info.token_endpoint_auth_method not in (
            "none",
            "client_secret_post",
            "client_secret_basic",
        ):
            raise RegistrationError(
                "invalid_client_metadata", "Unsupported client authentication"
            )
        save(
            "client",
            client_info.client_id,
            client_info.model_dump(mode="json"),
            365 * 86400,
        )

    async def get_client(self, client_id):
        row = read("client", client_id)
        return OAuthClientInformationFull(**row) if row else None

    async def authorize(self, client, params):
        if params.resource not in (None, self.resource):
            raise AuthorizeError("invalid_request", "Wrong resource")
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", params.code_challenge):
            raise AuthorizeError("invalid_request", "S256 PKCE required")
        scopes = params.scopes or (client.scope or "").split()
        if "mcp" not in scopes:
            raise AuthorizeError("invalid_scope", "mcp required")
        flow = secrets.token_urlsafe(32)
        save(
            "flow",
            flow,
            {
                **params.model_dump(mode="json"),
                "client_id": client.client_id,
                "resource": self.resource,
                "scopes": scopes,
            },
            600,
        )
        return self.issuer + "/consent?flow=" + flow

    async def consent(self, request):
        flow = request.query_params.get("flow", "")
        data = read("flow", flow)
        if not data:
            return HTMLResponse("요청이 만료되었습니다. 앱에서 다시 연결하세요.", 400)
        if request.method == "GET":
            return HTMLResponse(login_page(data["redirect_uri"]))
        if request.headers.get("origin") != self.issuer:
            return HTMLResponse("Invalid origin", 403)
        form = await request.form()
        subject = digest(str(form.get("key", "")))
        if form.get("action") == "allow" and not read("user", subject):
            return HTMLResponse("로그인 키를 확인하고 뒤로 가서 다시 입력하세요.", 403)
        if not read("flow", flow, consume=True):
            return HTMLResponse("Expired", 400)
        result = {"iss": self.issuer}
        state = data.pop("state")
        if state is not None:
            result["state"] = state
        if form.get("action") == "allow":
            code = secrets.token_urlsafe(32)
            save(
                "code",
                code,
                {**data, "subject": subject, "expires_at": int(time.time()) + 120},
                120,
            )
            result["code"] = code
        else:
            result["error"] = "access_denied"
        return RedirectResponse(data["redirect_uri"] + "?" + urlencode(result), 303)

    async def load_authorization_code(self, client, code):
        row = read("code", code)
        return AuthorizationCode(code=code, **row) if row else None

    async def load_refresh_token(self, client, refresh_token):
        row = read("refresh", refresh_token)
        return RefreshToken(token=refresh_token, **row) if row else None

    async def load_access_token(self, token):
        row = read("access", token)
        if row and row["resource"] == self.resource and read("user", row["subject"]):
            return AccessToken(token=token, **row)
        return None

    def issue(self, kind, key, scopes):
        grant = read(kind, key, consume=True)
        if not grant or not read("user", grant["subject"]):
            raise TokenError("invalid_grant", "Expired or revoked")
        if "mcp" not in scopes:
            raise TokenError("invalid_scope", "mcp required")
        data = {k: grant[k] for k in ("client_id", "subject", "resource")}
        data["scopes"] = scopes
        access = "ld_" + secrets.token_urlsafe(32)
        refresh = secrets.token_urlsafe(40)
        now = int(time.time())
        save("access", access, {**data, "expires_at": now + 3600}, 3600)
        save("refresh", refresh, {**data, "expires_at": now + 2592000}, 2592000)
        return OAuthToken(
            access_token=access,
            refresh_token=refresh,
            expires_in=3600,
            scope=" ".join(scopes),
        )

    async def exchange_authorization_code(self, client, authorization_code):
        return self.issue("code", authorization_code.code, authorization_code.scopes)

    async def exchange_refresh_token(self, client, refresh_token, scopes):
        return self.issue("refresh", refresh_token.token, scopes)

    async def revoke_token(self, token):
        read(
            "access" if isinstance(token, AccessToken) else "refresh",
            token.token,
            consume=True,
        )


def login_page(callback):
    return f"""<!doctype html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>법령 비교 도구 연결</title>
<style>body{{margin:8vh auto;padding:20px;max-width:28em;line-height:1.6;font-family:system-ui;color:#183039}}
code{{overflow-wrap:anywhere}} input,button{{padding:12px;font-size:1rem;border:1px solid #728a90;border-radius:6px}}
input{{width:100%;box-sizing:border-box;margin:8px 0 20px}}button:first-of-type{{background:#00665b;color:white}}</style>
<main><b>Law Semantic Diff</b><h1>법령 비교 도구 연결</h1>
<p>연결을 요청한 앱이 법령 조회, 인용 추적, 실험 결과 확인과 규칙 비교를 수행할 수 있습니다.
도구 입력은 AWS 서울 리전으로 전송됩니다. 앱은 접근 권한을 갱신할 수 있습니다.</p>
<p>승인 후 돌아갈 주소<br><code>{escape(callback)}</code></p>
<p>직접 시작한 연결만 승인하세요. 대화창에는 로그인 키를 입력하지 마세요.</p>
<form method="post"><label>운영자가 발급한 로그인 키<input name="key" type="password" autocomplete="off" required></label>
<button name="action" value="allow">연결 승인</button>
<button name="action" value="deny" formnovalidate>취소</button></form></main></html>"""


def routes(provider):
    async def resource(request):
        return JSONResponse(
            {
                "resource": provider.resource,
                "authorization_servers": [provider.issuer],
                "scopes_supported": SCOPES,
                "bearer_methods_supported": ["header"],
            }
        )

    auth = create_auth_routes(
        provider,
        AnyHttpUrl(provider.issuer),
        client_registration_options=ClientRegistrationOptions(
            enabled=True, valid_scopes=SCOPES, default_scopes=SCOPES
        ),
        revocation_options=RevocationOptions(enabled=True),
    )
    return Router(
        routes=[
            *auth,
            Route("/consent", provider.consent, methods=["GET", "POST"]),
            Route(RESOURCE, resource),
            Route(RESOURCE + "/mcp", resource),
        ]
    )


def dispatch(provider, event, context):
    """Bridge Lambda HTTP v2 and SDK discovery, client registration and token routes."""
    import base64
    from urllib.parse import parse_qs, unquote

    from mangum import Mangum

    path = event["requestContext"]["http"]["path"]
    if path in ("/token", "/revoke", "/register"):
        try:
            body = event.get("body") or ""
            if event.get("isBase64Encoded"):
                body = base64.b64decode(body).decode()
            if path == "/register":
                payload = json.loads(body)
                if not isinstance(payload, dict):
                    raise ValueError
                if payload.get("grant_types") == ["authorization_code"]:
                    payload["grant_types"].append("refresh_token")
                event["body"] = json.dumps(payload)
            else:
                form = parse_qs(body, keep_blank_values=True)
                if path == "/revoke":
                    form.setdefault("client_secret", [""])
                if form.get("resource", [provider.resource]) != [provider.resource]:
                    raise ValueError
                auth = event["headers"].get("authorization", "")
                if auth.startswith("Basic ") and not form.get("client_id"):
                    pair = base64.b64decode(auth[6:]).decode()
                    form["client_id"] = [unquote(pair.split(":", 1)[0])]
                event["body"] = urlencode(form, doseq=True)
            event["isBase64Encoded"] = False
        except (ValueError, TypeError):
            return {
                "statusCode": 400,
                "body": '{"error":"invalid_request"}',
                "headers": {"content-type": "application/json"},
            }
    response = Mangum(routes(provider), lifespan="off")(event, context)
    headers = response.setdefault("headers", {})
    headers.update(
        {
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "x-content-type-options": "nosniff",
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
        }
    )
    if (
        path == "/.well-known/oauth-authorization-server"
        and response["statusCode"] == 200
        and response.get("body")
    ):
        metadata = json.loads(response["body"])
        metadata.update(
            issuer=provider.issuer,
            authorization_response_iss_parameter_supported=True,
            token_endpoint_auth_methods_supported=[
                "client_secret_post",
                "client_secret_basic",
                "none",
            ],
        )
        response["body"] = json.dumps(metadata)
        headers.pop("content-length", None)
    if path == "/authorize" and "error=" in headers.get("location", ""):
        headers["location"] += "&" + urlencode({"iss": provider.issuer})
    return response
