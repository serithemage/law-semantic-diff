"""Build a complete, reproducible article index. Refuse partial inventories."""

import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from .collect import PIN
from .relations import edges, index_names

SCHEMA = """
CREATE TABLE law(id TEXT PRIMARY KEY, name TEXT, kind TEXT, mst TEXT, effective TEXT, agency TEXT, source TEXT);
CREATE TABLE node(id TEXT PRIMARY KEY, law TEXT, article TEXT, title TEXT, body TEXT);
CREATE TABLE edge(src TEXT,dst TEXT,kind TEXT,level TEXT,evidence TEXT,detail TEXT);
CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);
"""
INDEXES = """
CREATE INDEX outgoing ON edge(src);
CREATE INDEX incoming ON edge(dst);
CREATE INDEX bylaw ON node(law);
CREATE INDEX lawname ON law(name);
CREATE VIEW interlaw AS SELECT substr(src,1,6) origin,substr(dst,1,6) target,kind,level,count(*) weight FROM edge WHERE substr(src,1,6)!=substr(dst,1,6) GROUP BY 1,2,3,4;
"""


def rows_for(folder, lid, row):
    mst, date, source, rows = json.loads(
        (folder / "cache" / (lid + ".json")).read_text()
    )
    if not rows or mst != row["법령일련번호"] or date != row["시행일자"]:
        raise ValueError(f"missing or stale law {lid}")
    return source, rows


def build(db, folder):
    laws = json.loads((folder / "list.json").read_text())
    names = index_names(laws)
    db.executescript(SCHEMA)
    known = set()
    count = Counter()
    for lid, row in laws.items():
        source, rows = rows_for(folder, lid, row)
        count[source] += 1
        db.execute(
            "INSERT INTO law VALUES(?,?,?,?,?,?,?)",
            (
                lid,
                row["법령명한글"],
                row["법령구분명"],
                row["법령일련번호"],
                row["시행일자"],
                row["소관부처명"],
                source,
            ),
        )
        nodes = [
            (lid + ":" + n, lid, n, title, text)
            for n, title, text in [("*", "", ""), *rows]
        ]
        known.update(x[0] for x in nodes)
        db.executemany("INSERT INTO node VALUES(?,?,?,?,?)", nodes)
    for lid, row in laws.items():
        _, rows = rows_for(folder, lid, row)
        db.executemany(
            "INSERT INTO edge VALUES(?,?,?,?,?,?)", edges(laws, rows, lid, names, known)
        )
    db.executescript(INDEXES)
    stats = {
        "deleted_markers": db.execute(
            "select count(*) from node where ltrim(body) like '삭제%'"
        ).fetchone()[0],
        "laws_with_outgoing": db.execute(
            "select count(distinct substr(src,1,6)) from edge where dst is not null"
        ).fetchone()[0],
        "pin": PIN,
        "laws": len(laws),
        "sources": dict(count),
        "articles": len(known) - len(laws),
        "numberless": db.execute(
            "select count(*) from node where article='0'"
        ).fetchone()[0],
        "empty": db.execute(
            "select count(*) from node where article!='*' and body=''"
        ).fetchone()[0],
        "resolved": dict(
            db.execute(
                "select level,count(*) from edge where dst is not null group by level"
            )
        ),
        "by_kind": dict(
            db.execute(
                "select kind,count(*) from edge where dst is not null group by kind"
            )
        ),
        "unresolved": db.execute(
            "select count(*) from edge where dst is null"
        ).fetchone()[0],
        "interlaw": db.execute(
            "select count(*) from edge where substr(src,1,6)!=substr(dst,1,6)"
        ).fetchone()[0],
        "law_pairs": db.execute(
            "select count(*) from (select distinct substr(src,1,6),substr(dst,1,6) from edge where substr(src,1,6)!=substr(dst,1,6))"
        ).fetchone()[0],
        "law_types": dict(db.execute("select kind,count(*) from law group by kind")),
    }
    db.execute(
        "insert into meta values('summary',?)", (json.dumps(stats, ensure_ascii=False),)
    )
    db.commit()
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("database", type=Path)
    args = parser.parse_args()
    temp = args.database.with_suffix(".building")
    temp.unlink(missing_ok=True)
    with closing(sqlite3.connect(temp)) as db:
        stats = build(db, args.folder)
    temp.replace(args.database)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
