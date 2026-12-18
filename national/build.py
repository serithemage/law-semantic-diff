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


# Additions stay outside SCHEMA so that earlier editions and the pinned research
# snapshot keep their layout. A missing table means the data was never collected.
EXTRA = """
CREATE TABLE article_date(node TEXT PRIMARY KEY, effective TEXT, changed TEXT);
CREATE TABLE upcoming_law(key TEXT PRIMARY KEY, id TEXT, mst TEXT, effective TEXT, promulgated TEXT, name TEXT, amendment TEXT, status TEXT);
CREATE TABLE upcoming_node(version TEXT, law TEXT, article TEXT, title TEXT, body TEXT, effective TEXT, changed TEXT);
CREATE INDEX upcoming_article ON upcoming_node(law, article);
"""


def rows_for(folder, lid, row):
    mst, date, source, rows, *dates = json.loads(
        (folder / "cache" / (lid + ".json")).read_text()
    )
    if not rows or mst != row["법령일련번호"] or date != row["시행일자"]:
        raise ValueError(f"missing or stale law {lid}")
    return source, rows, dates[0] if dates else {}


def extend(db, folder, laws):
    """Store article dates and upcoming versions apart from the current graph."""
    db.executescript(EXTRA)
    for lid, row in laws.items():
        _, _, dates = rows_for(folder, lid, row)
        db.executemany(
            "INSERT INTO article_date VALUES(?,?,?)",
            [(f"{lid}:{n}", *pair) for n, pair in dates.items()],
        )
    path = folder / "upcoming.json"
    if not path.exists():
        return
    data = json.loads(path.read_text())
    for key, item in data["versions"].items():
        db.execute(
            "INSERT INTO upcoming_law VALUES(?,?,?,?,?,?,?,?)",
            (
                key,
                item["법령ID"],
                item["법령일련번호"],
                item["시행일자"],
                item["공포일자"],
                item["법령명한글"],
                item["제개정구분명"],
                item["status"],
            ),
        )
        db.executemany(
            "INSERT INTO upcoming_node VALUES(?,?,?,?,?,?,?)",
            [(key, item["법령ID"], *r) for r in item["rows"]],
        )
    states = Counter(item["status"] for item in data["versions"].values())
    summary = data["meta"] | {
        "versions": len(data["versions"]),
        "pending": states["pending"],
        "failed": states["failed"],
    }
    db.execute(
        "insert into meta values('upcoming',?)",
        (json.dumps(summary, ensure_ascii=False, sort_keys=True),),
    )


def build(db, folder):
    laws = json.loads((folder / "list.json").read_text())
    names = index_names(laws)
    db.executescript(SCHEMA)
    known = set()
    count = Counter()
    for lid, row in laws.items():
        source, rows, _ = rows_for(folder, lid, row)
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
        _, rows, _ = rows_for(folder, lid, row)
        db.executemany(
            "INSERT INTO edge VALUES(?,?,?,?,?,?)", edges(laws, rows, lid, names, known)
        )
    db.executescript(INDEXES)
    extend(db, folder, laws)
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
