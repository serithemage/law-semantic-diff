"""Embed the inter-statute projection in a self-contained offline viewer."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path


def export(db, output):
    laws = {
        k: [name, kind, mst, date]
        for k, name, kind, mst, date in db.execute(
            "SELECT id,name,kind,mst,effective FROM law"
        )
    }
    indexed = {lid: i for i, lid in enumerate(laws)}
    links = []
    for src, dst, kind in db.execute(
        "SELECT src,dst,kind FROM edge WHERE substr(src,1,6)!=substr(dst,1,6) ORDER BY src,dst,kind"
    ):
        links.append([indexed[src[:6]], indexed[dst[:6]], src[7:], dst[7:], kind])
    template = Path(__file__).with_name("explorer.html").read_text()
    data = json.dumps([laws, links], ensure_ascii=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )
    output.write_text(template.replace("/*DATA*/null", data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with closing(
        sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        export(db, args.output)
