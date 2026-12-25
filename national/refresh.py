"""Publish a verified service edition. The research snapshot stays read-only."""

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from contextlib import closing
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from .build import build
from .collect import inventory, upcoming
from .edition import PINNED, download
from .portable import checksum
from .retired import RETIRED
from .sync import save, sync
from .sync import upcoming as fetch_upcoming

KST = timezone(timedelta(hours=9))
# Same limit as the delay notice shown to users for current law.
STALE = timedelta(hours=48)
FIELDS = ("법령명한글", "법령구분명", "법령일련번호", "시행일자", "소관부처명")


def validate_inventory(laws):
    if not laws:
        raise ValueError("Empty inventory")
    for lid, row in laws.items():
        if not (
            re.fullmatch(r"[0-9]{6}", lid)
            and row["법령ID"] == lid
            and row["법령명한글"]
            and row["법령일련번호"].isdigit()
            and len(row["시행일자"]) == 8
        ):
            raise ValueError("Invalid law record")
        datetime.strptime(row["시행일자"], "%Y%m%d")
        if row.get("공포일자"):
            datetime.strptime(row["공포일자"], "%Y%m%d")


def verify(path, laws):
    validate_inventory(laws)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("pragma quick_check").fetchone() != ("ok",):
            raise ValueError("Invalid database")
        actual = {
            k: tuple(fields)
            for k, *fields in db.execute(
                "select id,name,kind,mst,effective,agency from law"
            )
        }
        expected = {k: tuple(r[f] for f in FIELDS) for k, r in laws.items()}
        if actual != expected:
            raise ValueError("Inventory mismatch")
        if db.execute(
            "select 1 from law l where not exists (select 1 from node n where n.law=l.id and n.article!='*') limit 1"
        ).fetchone():
            raise ValueError("Missing articles")
        if db.execute(
            "select 1 from edge e left join node a on e.src=a.id left join node b on e.dst=b.id where a.id is null or (e.dst is not null and b.id is null) limit 1"
        ).fetchone():
            raise ValueError("Broken reference")
        names = tables(db)
        if (
            "article_date" in names
            and db.execute(
                "select 1 from article_date d left join node n on d.node=n.id where n.id is null limit 1"
            ).fetchone()
        ):
            raise ValueError("Broken article date")
        if (
            "upcoming_node" in names
            and db.execute(
                "select 1 from upcoming_node n left join upcoming_law l on n.version=l.key where l.key is null or l.status!='collected' limit 1"
            ).fetchone()
        ):
            raise ValueError("Broken upcoming version")


def tables(db):
    return {
        r[0] for r in db.execute("select name from sqlite_master where type='table'")
    }


def stored_upcoming(db):
    """Read back upcoming versions. Editions built before this data return None."""
    if "upcoming_law" not in tables(db):
        return None
    meta = db.execute("select value from meta where key='upcoming'").fetchone()
    if not meta:
        return None
    meta = json.loads(meta[0])
    versions = {}
    for key, lid, mst, effective, issued, name, amendment, status in db.execute(
        "select * from upcoming_law order by rowid"
    ).fetchall():
        versions[key] = {
            "법령ID": lid,
            "법령일련번호": mst,
            "법령명한글": name,
            "시행일자": effective,
            "공포일자": issued,
            "제개정구분명": amendment,
            "status": status,
            "rows": [
                list(row)
                for row in db.execute(
                    "select article,title,body,effective,changed from upcoming_node where version=? order by rowid",
                    (key,),
                )
            ],
        }
    return {
        "meta": {k: meta[k] for k in ("collected_at", "inventory")},
        "versions": versions,
    }


def upcoming_plan(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if "upcoming_law" not in tables(db):
            return None
        meta = db.execute("select value from meta where key='upcoming'").fetchone()
        # One stored article lets the deployment check read upcoming text end to end.
        # A law that is also in force is preferred because editions can compare it.
        sample = db.execute(
            """select n.law,n.version,n.article,l.id is not null from upcoming_node n
               left join law l on l.id=n.law order by l.id is null,n.rowid limit 1"""
        ).fetchone()
    if not meta:
        return None
    meta = json.loads(meta[0])
    plan = {k: meta[k] for k in ("inventory", "pending")}
    if sample:
        plan["sample"] = dict(zip(("law", "version", "number"), sample[:3])) | {
            "current": bool(sample[3])
        }
    return plan


def rebuild(previous, old, laws, work, listing=None, checked=None):
    validate_inventory(laws)
    # A law that left the list is dropped only after its review is recorded.
    missing = old.keys() - laws.keys() - RETIRED.keys()
    if missing:
        raise ValueError(f"Review missing laws before publication: {sorted(missing)}")
    cache = work / "cache"
    cache.mkdir()
    (work / "list.json").write_text(json.dumps(laws, ensure_ascii=False))
    with closing(
        sqlite3.connect(previous.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        dated = "article_date" in tables(db)
        for lid, source in db.execute("select id,source from law").fetchall():
            if old[lid] != laws.get(lid):
                continue
            rows = db.execute(
                "select article,title,body from node where law=? and article!='*' order by rowid",
                (lid,),
            ).fetchall()
            dates = (
                {
                    n: [effective, changed]
                    for n, effective, changed in db.execute(
                        "select n.article,d.effective,d.changed from article_date d join node n on n.id=d.node where n.law=?",
                        (lid,),
                    )
                }
                if dated
                else {}
            )
            save(cache, lid, laws[lid], source, rows, dates)
        stored = stored_upcoming(db)
    sync(work)
    if listing is not None:
        stored = {
            "meta": {
                "collected_at": (checked or datetime.now(UTC)).isoformat(),
                "inventory": hashlib.sha256(encode(listing)).hexdigest(),
            },
            "versions": fetch_upcoming(listing, stored["versions"] if stored else {}),
        }
    # Without a new list the earlier data and its collection time are kept as is.
    if stored:
        (work / "upcoming.json").write_text(json.dumps(stored, ensure_ascii=False))
    path = work / "next.sqlite"
    with closing(sqlite3.connect(path)) as db:
        build(db, work)
    verify(path, laws)
    return path


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True).encode()


def read(client, bucket, key, **options):
    obj = client.get_object(Bucket=bucket, Key=key, **options)
    return json.loads(obj["Body"].read()), obj["ETag"]


def activate(client, bucket, manifest, etag):
    condition = {"IfMatch": etag} if etag else {"IfNoneMatch": "*"}
    client.put_object(
        Bucket=bucket, Key="current.json", Body=encode(manifest), **condition
    )


def stage(client, bucket, path, laws, work, checked=None):
    verify(path, laws)
    sha = checksum(path)
    packed = work / "edition.gz"
    with path.open("rb") as src, gzip.open(packed, "wb", compresslevel=5) as out:
        shutil.copyfileobj(src, out)
    data = encode(laws)
    index = hashlib.sha256(data).hexdigest()
    manifest = PINNED | {"sha256": sha, "inventory": index}
    plan = upcoming_plan(path)
    if plan:
        manifest["upcoming"] = plan
    if checked:
        manifest.update(
            version=f"law-{sha}",
            as_of=checked.astimezone(KST).date().isoformat(),
            checked_at=checked.isoformat(),
        )
    client.upload_file(str(packed), bucket, f"editions/{sha}.sqlite.gz")
    client.put_object(Bucket=bucket, Key=f"inventories/{index}.json", Body=data)
    restore(client, bucket, manifest, work / "roundtrip.sqlite")
    return manifest


def load_inventory(client, bucket, manifest):
    index = manifest["inventory"]
    laws, _ = read(client, bucket, f"inventories/{index}.json")
    if hashlib.sha256(encode(laws)).hexdigest() != index:
        raise ValueError("Inventory checksum mismatch")
    validate_inventory(laws)
    return laws


def restore(client, bucket, manifest, path):
    laws = load_inventory(client, bucket, manifest)
    download(client, bucket, manifest, path)
    verify(path, laws)


def remember(current, updated):
    """Preserve one verified snapshot per collection date, including rollbacks."""
    history = dict(current.get("history", {}))
    history[current["as_of"]] = {k: v for k, v in current.items() if k != "history"}
    history.pop(updated["as_of"], None)
    return updated | {"history": history}


def upcoming_listing():
    """Upcoming versions are supplementary. Their failure must not block current law."""
    try:
        return upcoming()
    except (ValueError, OSError, subprocess.SubprocessError, ET.ParseError) as exc:
        # Never log the message. An upstream response can echo caller details.
        print("Upcoming inventory held", type(exc).__name__, flush=True)
        return None


def refresh(client, bucket, work):
    current, etag = read(client, bucket, "current.json")
    old = load_inventory(client, bucket, current)
    laws = inventory()
    validate_inventory(laws)
    checked = datetime.now(UTC)
    listing = upcoming_listing()
    plan = current.get("upcoming") or {}
    # Unfetched versions from a bounded batch are completed on following runs.
    fresh = listing is None or (
        hashlib.sha256(encode(listing)).hexdigest() == plan.get("inventory")
        and not plan.get("pending")
    )
    if laws == old and fresh:
        updated = current | {"checked_at": checked.isoformat()}
    else:
        previous = work / "previous.sqlite"
        download(client, bucket, current, previous)
        path = rebuild(previous, old, laws, work, listing, checked)
        if inventory() != laws:
            raise ValueError("Inventory changed during rebuild")
        updated = stage(client, bucket, path, laws, work, checked)
    # A new manifest starts without the mark, so it is carried explicitly.
    updated = {k: v for k, v in updated.items() if k != "upcoming_held_since"}
    held = listing is None and (
        current.get("upcoming_held_since") or checked.isoformat()
    )
    if held:
        updated["upcoming_held_since"] = held
    updated = remember(current, updated)
    activate(client, bucket, updated, etag)
    if held and checked - datetime.fromisoformat(held) >= STALE:
        # Current law is already published. The error only reaches the operator alarm.
        raise RuntimeError("Upcoming inventory unavailable since " + held)
    return updated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["bootstrap", "refresh", "rollback", "verify"]
    )
    parser.add_argument("--version-id")
    args = parser.parse_args()
    # Bulk transfers must not inherit the short timeouts of Lambda requests.
    import boto3
    from botocore.config import Config

    client = boto3.client(
        "s3",
        config=Config(
            connect_timeout=30,
            read_timeout=120,
            retries={"mode": "standard", "total_max_attempts": 4},
        ),
    )
    bucket = os.environ["LAW_EDITION_BUCKET"]
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        if args.action == "bootstrap":
            from .check import check

            path = Path("national.sqlite")
            with closing(
                sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
            ) as db:
                check(db)
            laws = json.loads(Path("national-data/list.json").read_text())
            result = stage(client, bucket, path, laws, work)
            activate(client, bucket, result, None)
        elif args.action == "refresh":
            result = refresh(client, bucket, work)
        else:
            result, etag = read(client, bucket, "current.json")
            if args.action == "rollback":
                if not args.version_id:
                    parser.error("rollback requires --version-id for current.json")
                current = result
                result, _ = read(
                    client, bucket, "current.json", VersionId=args.version_id
                )
            restore(client, bucket, result, work / "restored.sqlite")
            if args.action == "rollback":
                result = remember(current, result)
                activate(client, bucket, result, etag)
        print(encode({k: v for k, v in result.items() if k != "history"}).decode())


if __name__ == "__main__":
    main()
