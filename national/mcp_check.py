"""Exercise the generated Desktop command or a local HTTP instance via an MCP client."""

import argparse
import asyncio
import json

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client

from .mcp_server import client_config


async def check(port=None):
    if port:
        transport = streamable_http_client(f"http://127.0.0.1:{port}/mcp")
    else:
        entry = client_config()["mcpServers"]["law-semantic-diff"]
        transport = stdio_client(StdioServerParameters(**entry))
    await check_transport(transport)


async def check_service(call, pointer):
    """Compare a deployed server with the published edition pointer."""
    article = await call("article_text", law="공직선거법", number="15")
    edition = article["edition"]
    # A server that cannot load the published edition answers from the research one.
    if edition.get("fallback") or edition["version"] != pointer["version"]:
        raise ValueError("server does not serve the published edition")
    if edition["as_of"] != pointer["as_of"] or edition["stale"]:
        raise ValueError("published edition is stale or mislabelled")
    editions = (await call("list_editions"))["editions"]
    if editions[-1] != {"as_of": pointer["as_of"], "version": pointer["version"]}:
        raise ValueError("published edition is not the latest listed")
    plan = pointer.get("upcoming")
    if not plan:
        if article["upcoming"]["status"] != "unknown":
            raise ValueError("upcoming text reported without a collection record")
        return
    if article["upcoming"]["status"] not in ("collected", "partial"):
        raise ValueError("collected upcoming data is not served")
    sample = plan.get("sample")
    if not sample:
        return
    text = await call(
        "article_text",
        law=sample["law"],
        number=sample["number"],
        upcoming_version=sample["version"],
    )
    if text["listing"] != "시행예정" or not text["body"]:
        raise ValueError("upcoming article text is not served")
    if text["edition"]["version"] != pointer["version"]:
        raise ValueError("upcoming text came from another edition")
    if len(editions) > 1 and sample["current"]:
        report = await call(
            "compare_editions",
            law=sample["law"],
            before=editions[0]["as_of"],
            after=pointer["as_of"],
            limit=1,
        )
        if report["after"]["edition"]["version"] != pointer["version"]:
            raise ValueError("comparison used another edition")
        listed = report["after"]["upcoming"]["versions"]
        if sample["version"] not in [v["version"] for v in listed]:
            raise ValueError("comparison omits the upcoming version")


async def check_transport(transport, pointer=None):
    async with transport as streams, ClientSession(*streams[:2]) as session:
        await session.initialize()
        tools = (await session.list_tools()).tools
        actual = {t.name for t in tools}
        core = {
            "compare_spec",
            "experiment_results",
            "trace_references",
            "article_text",
        }
        remote = core | {"list_editions", "compare_editions"}
        if actual not in (core, remote) or any(
            not t.annotations or not t.annotations.readOnlyHint for t in tools
        ):
            raise ValueError("unexpected read-only tool list")

        async def call(name, **args):
            result = await session.call_tool(name, args)
            if result.isError or not result.structuredContent:
                raise ValueError(f"{name} failed")
            print(f"OK {name}")
            return result.structuredContent

        article = await call("article_text", law="공직선거법", number="15")
        if (
            not article["edition"]["version"]
            or not article["effective"]
            or not article["url"]
        ):
            raise ValueError("missing edition metadata")
        if (
            article["edition"]["version"] == "data-2026-12-13"
            and "18세 이상의 국민" not in article["body"]
        ):
            raise ValueError("article text mismatch")
        # The research edition predates article dates. It must say so, not guess.
        if article["listing"] != "현행" or (
            article["edition"]["version"] == "data-2026-12-13"
            and (
                article["article_effective"]["status"] != "unknown"
                or article["upcoming"]["status"] != "unknown"
            )
        ):
            raise ValueError("unexpected article date")
        graph = await call(
            "trace_references", law="공직선거법", number="15", reverse=True
        )
        if graph["edition"]["version"] == "data-2026-12-13" and not any(
            p[-1]["id"] == "001723:9" for p in graph["paths"]
        ):
            raise ValueError("missing referendum link")
        result = await call("experiment_results")
        if (
            result["edition"]["version"] != "data-2026-12-13"
            or result["candidates"] != 33
            or result["counts"]["changed"] != 6
        ):
            raise ValueError("unexpected experiment")
        spec = {
            "domain": {"age": [0, 120]},
            "before": ["age", ">=", 18],
            "after": ["age", ">=", 17],
        }
        delta = await call("compare_spec", spec_json=json.dumps(spec))
        if delta["gained"] != {"age": 17} or delta["lost"] is not None:
            raise ValueError("unexpected witness")
        if actual == remote:
            editions = (await call("list_editions"))["editions"]
            if len(editions) > 1:
                first, last = editions[0]["as_of"], editions[-1]["as_of"]
                report = await call(
                    "compare_editions", law="001725", before=first, after=last, limit=1
                )
                if (
                    report["before"]["edition"] != editions[0]
                    or report["after"]["edition"] != editions[-1]
                ):
                    raise ValueError("edition mismatch")
        invalid = await session.call_tool(
            "trace_references", {"law": "공직선거법", "number": "15", "depth": 4}
        )
        if not invalid.isError:
            raise ValueError("invalid depth accepted")
        if pointer:
            if actual != remote:
                raise ValueError("archive tools are missing")
            await check_service(call, pointer)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--http-port", type=int)
    asyncio.run(check(parser.parse_args().http_port))
