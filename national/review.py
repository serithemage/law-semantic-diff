"""Review a single proposed relation with GPT-6.3-Astra using two public article bodies."""

import argparse
import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from astra_generate import MODEL
from compound_generate import generate
from dual_generate import digest
from lawdiff import unique_keys

PROMPT = Path(__file__).with_name("review.txt")


def pair(db, source, target):
    data = {}
    for label, key in [("source", source), ("target", target)]:
        row = db.execute(
            """SELECT name,mst,effective,article,title,body FROM node JOIN law ON node.law=law.id WHERE node.id=?""",
            (key,),
        ).fetchone()
        if not row or not row[-1]:
            raise ValueError(f"missing article text: {key}")
        data[label] = dict(
            zip(
                ("law", "mst", "effective", "article", "title", "body"),
                row,
                strict=True,
            )
        )
    return data


def verify(data, record):
    source = json.dumps(data, ensure_ascii=False)
    if record["model"] != MODEL or record["prompt_sha256"] != digest(
        (PROMPT.read_text() + source).encode()
    ):
        raise ValueError("wrong model or stale article pair")
    result = json.loads(record["raw"], object_pairs_hook=unique_keys)
    if result["status"] not in ("conditional", "unsupported", "insufficient"):
        raise ValueError("invalid classification")
    for side in ("source", "target"):
        quote = result[side + "_quote"]
        if not quote.strip() or quote not in data[side]["body"]:
            raise ValueError(f"unmatched {side} quote")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("target")
    parser.add_argument("record", type=Path)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--database", type=Path, default=Path("national.sqlite"))
    args = parser.parse_args()
    with closing(
        sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        data = pair(db, args.source, args.target)
    if args.live:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "pair.json"
            path.write_text(json.dumps(data, ensure_ascii=False))
            generate(path, args.record, PROMPT)
    print(
        json.dumps(
            verify(data, json.loads(args.record.read_text())),
            ensure_ascii=False,
            indent=2,
        )
    )
