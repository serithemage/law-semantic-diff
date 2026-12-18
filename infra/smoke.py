"""Verify the deployed endpoint using AWS CLI credentials without printing secrets."""

import asyncio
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
        await check_transport(streamable_http_client(endpoint, http_client=client))


if __name__ == "__main__":
    asyncio.run(main())
