"""Read-only Law Semantic Diff tools for local stdio or a loopback HTTP gateway."""

import argparse
import json
import os
import shutil
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from lawdiff import compare, unique_keys
from lawdiff.io import read
from national.changes import archived, available
from national.edition import PINNED, catalog, describe, materialize, select
from national.effective import read_article
from national.query import lookup, trace

ROOT = Path(__file__).resolve().parents[1]
READ_ONLY = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
)


def client_config():
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("uv is required for the generated launch command")
    return {
        "mcpServers": {
            "law-semantic-diff": {
                "command": str(Path(uv).absolute()),
                "args": [
                    "--directory",
                    str(ROOT),
                    "run",
                    "--locked",
                    "--extra",
                    "mcp",
                    "python",
                    "-m",
                    "national.mcp_server",
                ],
            }
        }
    }


def create_server(database, port=8000):
    server = FastMCP(
        "Law Semantic Diff",
        host="127.0.0.1",
        port=port,
        stateless_http=True,
        json_response=True,
        instructions="Report the statute edition and any freshness warning. Experiments always use the frozen research edition. State assumptions and distinguish candidate links from proven legal effects.",
    )

    @contextmanager
    def opened(as_of=""):
        if as_of:
            manifest = catalog().get(as_of)
            if not manifest:
                raise ValueError(
                    "저장되지 않은 판본입니다. 사용 가능한 기준일을 확인하세요."
                )
            path = materialize(database, [manifest])[0]
            edition = describe(manifest)
        else:
            path, edition = select(database)
        with closing(
            sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            yield db, edition

    @server.tool(annotations=READ_ONLY)
    def article_text(
        law: str,
        number: str,
        offset: int = 0,
        as_of: str = "",
        upcoming_version: str = "",
    ) -> dict[str, object]:
        """Read up to 4000 characters of a Korean article from the snapshot. Optional as_of selects an exact stored YYYY-MM-DD edition. Use 공직선거법 and 15, or an ID and 24의3. The body is current law. article_effective is the article's own effective date, or unknown when not collected. upcoming lists not-yet-effective text of the article. Pass one of its version keys as upcoming_version to read that text instead."""
        if offset < 0:
            raise ValueError("offset must be nonnegative")
        with opened(as_of) as (db, edition):
            row = read_article(db, edition["as_of"], law, number, upcoming_version)
        body = row["body"]
        row["body"] = body[offset : offset + 4000]
        row["next_offset"] = offset + 4000 if offset + 4000 < len(body) else None
        return row | {"edition": edition}

    @server.tool(annotations=READ_ONLY)
    def trace_references(
        law: str,
        number: str,
        reverse: bool = True,
        depth: int = 1,
        inferred: bool = False,
        limit: int = 10,
    ) -> dict[str, object]:
        """Find Korean citation paths, not legal conclusions. reverse=true finds potential downstream effects. Depth 1–3, limit 1–25."""
        if not 1 <= depth <= 3 or not 1 <= limit <= 25:
            raise ValueError("depth 1..3 and limit 1..25 required")
        with opened() as (db, edition):
            key = lookup(db, law, number)
            name, mst, effective = db.execute(
                "select name,mst,effective from law where id=?", (key.split(":")[0],)
            ).fetchone()
            return {
                "edition": edition,
                "law": name,
                "effective": effective,
                "url": f"https://www.law.go.kr/lsInfoP.do?lsiSeq={mst}",
                "start": key,
                "reverse": reverse,
                **trace(db, key, reverse, depth, inferred, limit),
            }

    @server.tool(annotations=READ_ONLY)
    def experiment_results() -> dict[str, object]:
        """Summarize the saved hypothetical 18-to-17 election-age trial, excluding the root from candidate counts."""
        report = read(ROOT / "impact/results.json")
        return {k: report[k] for k in ("proposal", "counts", "candidates", "depth")} | {
            "edition": describe(PINNED),
            "findings": [
                {
                    k: row[k]
                    for k in (
                        "law",
                        "article",
                        "status",
                        "reason",
                        "delta",
                        "review_dependencies",
                    )
                    if k in row
                }
                for key, row in report["results"].items()
                if key != report["root"] and row["status"] in ("changed", "review")
            ],
        }

    @server.tool(annotations=READ_ONLY)
    async def compare_spec(spec_json: str) -> dict[str, object]:
        """Compare a small JSON DSL specification using Z3. Example: {"domain":{"age":[0,120]},"before":["age",">=",18],"after":["age",">=",17]}. Only the given rules are checked."""
        if len(spec_json) > 8000 or spec_json.count("[") + spec_json.count("{") > 100:
            raise ValueError("specification too large")
        return compare(json.loads(spec_json, object_pairs_hook=unique_keys))

    if os.getenv("LAW_EDITION_BUCKET"):

        @server.tool(annotations=READ_ONLY)
        def list_editions() -> dict[str, object]:
            """List exact dates and IDs of archived Korean statute snapshots available for comparison."""
            return available()

        @server.tool(annotations=READ_ONLY)
        def compare_editions(
            law: str,
            before: str,
            after: str,
            number: str = "",
            depth: int = 1,
            reverse: bool = False,
            inferred: bool = False,
            offset: int = 0,
            limit: int = 10,
        ) -> dict[str, object]:
            """Compare a Korean law by name or ID across two exact dates from list_editions (YYYY-MM-DD). Include lost and gained citation paths. Specify number for depth 2. Set reverse for incoming citations, inferred to include inferred links. Follow next_offset. Changes do not establish legal impact."""
            return archived(
                database,
                law,
                before,
                after,
                number=number,
                depth=depth,
                reverse=reverse,
                inferred=inferred,
                offset=offset,
                limit=limit,
            )

    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--claude-config", action="store_true")
    parser.add_argument(
        "--http",
        action="store_true",
        help="Bind unauthenticated Streamable HTTP to loopback only",
    )
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.claude_config:
        print(json.dumps(client_config(), ensure_ascii=False, indent=2))
        return
    db = ROOT / "national.sqlite"
    if not db.is_file():
        parser.error(
            "restore the database first: uv run --locked python -m national.portable national.sqlite --download"
        )
    create_server(db, args.port).run(
        transport="streamable-http" if args.http else "stdio"
    )


if __name__ == "__main__":
    main()
