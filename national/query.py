"""Find article dependencies or reverse impact candidates, with evidence paths."""

import argparse
import json
import sqlite3
from collections import deque
from contextlib import closing
from pathlib import Path


def lookup(db, law, article):
    rows = list(
        db.execute(
            "SELECT id FROM law WHERE id=? OR replace(name,' ','')=?",
            (law, law.replace(" ", "")),
        )
    )
    if len(rows) != 1:
        raise ValueError("법령명 또는 법령ID를 확인하세요")
    key = rows[0][0] + ":" + article.replace("제", "").replace("조", "")
    if not db.execute("select 1 from node where id=?", (key,)).fetchone():
        raise ValueError("조문 번호를 확인하세요")
    return key


def trace(db, start, reverse=False, depth=1, inferred=False, limit=100):
    queue = deque([(start, [])])
    seen = {start}
    left, right = ("dst", "src") if reverse else ("src", "dst")
    sql = f"""SELECT e.{right},l.name,n.article,e.kind,e.level,e.evidence,l.mst
       FROM edge e JOIN node n ON n.id=e.{right} JOIN law l ON n.law=l.id
       WHERE e.{left}=? AND (e.level='명시' OR ?)
       ORDER BY e.level,e.{right},e.kind,e.rowid"""
    paths = []
    while queue:
        node, path = queue.popleft()
        if len(path) >= depth:
            continue
        for key, name, no, kind, level, evidence, mst in db.execute(
            sql, (node, inferred)
        ):
            if key in seen:
                continue
            if len(paths) >= limit:
                return {"truncated": True, "paths": paths}
            seen.add(key)
            step = {
                "id": key,
                "law": name,
                "article": no,
                "kind": kind,
                "level": level,
                "quote": evidence,
                "source_id": key if reverse else node,
                "mst": mst,
            }
            extended = [*path, step]
            paths.append(extended)
            queue.append((key, extended))
    return {"truncated": False, "paths": paths}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("law")
    parser.add_argument("article")
    parser.add_argument("--database", type=Path, default=Path("national.sqlite"))
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--inferred", action="store_true")
    parser.add_argument("--depth", type=int, choices=range(1, 7), default=1)
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()
    with closing(
        sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        start = lookup(db, args.law, args.article)
        print(
            json.dumps(
                trace(db, start, args.reverse, args.depth, args.inferred, args.limit),
                ensure_ascii=False,
                indent=2,
            )
        )
