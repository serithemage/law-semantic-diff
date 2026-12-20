"""Verify the deployed endpoint against the published edition pointer.
Uses AWS CLI credentials and prints no secrets."""

import asyncio
import json
import subprocess

import httpx
from mcp.client.streamable_http import streamable_http_client

from national.mcp_check import check_transport


def aws(*args):
    return subprocess.check_output(
        ["aws", "--region", "ap-northeast-2", "--output", "text", *args], text=True
    ).strip()


async def main():
    endpoint = (
        aws(
            "lambda",
            "get-function-url-config",
            "--function-name",
            "lawdiff-mcp",
            "--query",
            "FunctionUrl",
        )
        + "mcp"
    )
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(endpoint, json={})
        if response.status_code != 401:
            raise RuntimeError(f"Expected unauthorized, got {response.status_code}")
        token = aws(
            "ssm",
            "get-parameter",
            "--name",
            "/lawdiff/mcp/token",
            "--with-decryption",
            "--query",
            "Parameter.Value",
        )
        client.headers["Authorization"] = f"Bearer {token}"
        bucket = aws(
            "lambda",
            "get-function-configuration",
            "--function-name",
            "lawdiff-mcp",
            "--query",
            "Environment.Variables.LAW_EDITION_BUCKET",
        )
        pointer = json.loads(aws("s3", "cp", f"s3://{bucket}/current.json", "-"))
        await check_transport(
            streamable_http_client(endpoint, http_client=client), pointer
        )
        print("OK published edition", pointer["version"], pointer["as_of"])


if __name__ == "__main__":
    asyncio.run(main())
