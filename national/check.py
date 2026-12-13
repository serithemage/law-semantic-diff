"""Offline integrity and evidence tests for a restored national snapshot."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .query import lookup, trace
from .review import pair, verify

HERE = Path(__file__).parent


def check(db):
    stats = json.loads((HERE / "summary.json").read_text())

    def expect(actual, expected):
        if actual != expected:
            raise ValueError((actual, expected))

    def scalar(sql):
        return db.execute(sql).fetchone()[0]

    expect(scalar("pragma quick_check"), "ok")
    expect(json.loads(scalar("select value from meta where key='summary'")), stats)
    expect(scalar("select count(*) from law"), stats["laws"])
    expect(scalar("select count(*) from node where article!='*'"), stats["articles"])
    expect(
        scalar(
            "select count(*) from law l where not exists(select 1 from node n where n.law=l.id and n.article!='*')"
        ),
        0,
    )
    expect(
        scalar(
            "select count(*) from edge e left join node a on e.src=a.id left join node b on e.dst=b.id where a.id is null or (e.dst is not null and b.id is null)"
        ),
        0,
    )
    expect(
        dict(
            db.execute(
                "select level,count(*) from edge where dst is not null group by level"
            )
        ),
        stats["resolved"],
    )
    expect(scalar("select count(*) from edge where dst is null"), stats["unresolved"])
    start = lookup(db, "공직선거법", "제16조")
    target = lookup(db, "지방자치법", "제10조")
    path = next(p for p in trace(db, start, depth=3)["paths"] if p[-1]["id"] == target)
    expect([s["article"] for s in path], ["28", "22", "10"])
    expect(
        any(
            p[-1]["id"] == start
            for p in trace(db, "001725:28", True, limit=1000)["paths"]
        ),
        True,
    )
    for n in ("28", "3"):
        record = json.loads((HERE / "reviews" / f"16-{n}.json").read_text())
        print("16 →", n, verify(pair(db, start, "001725:" + n), record)["status"])
    print("OK", stats["laws"], stats["articles"], sum(stats["resolved"].values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    with closing(
        sqlite3.connect(args.file.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        check(db)
