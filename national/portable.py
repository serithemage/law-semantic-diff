"""Versioned offline data. No SQL from the archive is executed."""

import argparse
import gzip
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .build import INDEXES, SCHEMA

BASE = Path(__file__).parent / "snapshot"
TABLES = {"law": 7, "node": 5, "edge": 6, "meta": 2}


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def pack(db, folder):
    manifest = {}
    folder.mkdir(parents=True, exist_ok=True)
    for table in TABLES:
        path = folder / (table + ".jsonl.gz")
        with gzip.GzipFile(filename=path, mode="wb", compresslevel=6, mtime=0) as out:
            for row in db.execute(f"select * from {table} order by rowid"):
                out.write(
                    (
                        json.dumps(row, ensure_ascii=False, separators=(",", ":"))
                        + "\n"
                    ).encode()
                )
        manifest[table] = checksum(path)
    (folder / "sha256.json").write_text(json.dumps(manifest, indent=2) + "\n")


def restore(db, folder):
    manifest = json.loads((folder / "sha256.json").read_text())
    db.executescript(SCHEMA)
    for table, count in TABLES.items():
        path = folder / (table + ".jsonl.gz")
        if checksum(path) != manifest[table]:
            raise ValueError(f"corrupt snapshot: {table}")
        with gzip.open(path, "rt", encoding="utf-8") as f:
            marks = ",".join(["?"] * count)
            db.executemany(
                f"insert into {table} values({marks})", (json.loads(line) for line in f)
            )
    db.executescript(INDEXES)
    db.commit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", type=Path)
    parser.add_argument("--pack", action="store_true")
    args = parser.parse_args()
    if args.pack:
        with closing(
            sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            pack(db, BASE)
    else:
        if args.db.exists():
            parser.error("use a new database path")
        tmp = args.db.with_suffix(".restoring")
        with closing(sqlite3.connect(tmp)) as db:
            restore(db, BASE)
        tmp.rename(args.db)
