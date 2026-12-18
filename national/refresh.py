"""Publish a verified service edition. The research snapshot stays read-only."""

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
from contextlib import closing
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from .build import build
from .collect import inventory
from .edition import PINNED, download
from .portable import checksum
from .sync import save, sync

KST = timezone(timedelta(hours=9))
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


def rebuild(previous, old, laws, work):
    validate_inventory(laws)
    missing = old.keys() - laws.keys()
    if missing:
        raise ValueError(f"Review missing laws before publication: {sorted(missing)}")
    cache = work / "cache"
    cache.mkdir()
    (work / "list.json").write_text(json.dumps(laws, ensure_ascii=False))
    with closing(
        sqlite3.connect(previous.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        for lid, source in db.execute("select id,source from law"):
            if old[lid] != laws[lid]:
                continue
            rows = db.execute(
                "select article,title,body from node where law=? and article!='*' order by rowid",
                (lid,),
            ).fetchall()
            save(cache, lid, laws[lid], source, rows)
    sync(work)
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


def refresh(client, bucket, work):
    current, etag = read(client, bucket, "current.json")
    old = load_inventory(client, bucket, current)
    laws = inventory()
    validate_inventory(laws)
    checked = datetime.now(UTC)
    if laws == old:
        updated = current | {"checked_at": checked.isoformat()}
    else:
        previous = work / "previous.sqlite"
        download(client, bucket, current, previous)
        path = rebuild(previous, old, laws, work)
        if inventory() != laws:
            raise ValueError("Inventory changed during rebuild")
        updated = stage(client, bucket, path, laws, work, checked)
    updated = remember(current, updated)
    activate(client, bucket, updated, etag)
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
