"""Read an atomic, checksummed service edition without changing the research DB."""

import gzip
import json
import logging
import os
import re
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path

from national.portable import checksum

PINNED = {"version": "data-2026-12-13", "as_of": "2026-12-13", "checked_at": None}


def describe(manifest, now=None):
    checked = manifest["checked_at"]
    stale = not checked or (now or datetime.now(UTC)) - datetime.fromisoformat(
        checked
    ) >= timedelta(hours=48)
    result = {field: manifest[field] for field in PINNED}
    result["stale"] = stale
    if stale:
        result["warning"] = (
            "최근 48시간 내 현행 여부를 확인하지 못했습니다. 공식 원문을 확인하세요."
        )
    return result


@cache
def storage():
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        config=Config(
            connect_timeout=2, read_timeout=5, retries={"total_max_attempts": 2}
        ),
    )


def download(client, bucket, manifest, destination):
    sha = manifest["sha256"]
    if not re.fullmatch("[0-9a-f]{64}", sha):
        raise ValueError("Invalid digest")
    temp = destination.with_suffix(".partial")
    try:
        response = client.get_object(Bucket=bucket, Key=f"editions/{sha}.sqlite.gz")
        with (
            response["Body"] as stream,
            gzip.GzipFile(fileobj=stream) as source,
            temp.open("wb") as out,
        ):
            while block := source.read(1024 * 1024):
                out.write(block)
        if checksum(temp) != sha:
            raise ValueError("Snapshot checksum mismatch")
        temp.replace(destination)
    finally:
        temp.unlink(missing_ok=True)


def select(database, folder=Path("/tmp")):
    bucket = os.getenv("LAW_EDITION_BUCKET")
    if not bucket:
        return database, describe(PINNED)
    try:
        client = storage()
        response = client.get_object(Bucket=bucket, Key="current.json")
        manifest = json.loads(response["Body"].read())
        meta = describe(manifest)
        if manifest["version"] == PINNED["version"]:
            return database, meta
        if not re.fullmatch("[0-9a-f]{64}", manifest["sha256"]):
            raise ValueError("Invalid service digest")
        path = folder / f"law-{manifest['sha256']}.sqlite"
        if not path.is_file():
            download(client, bucket, manifest, path)
            for old in folder.glob("law-*.sqlite"):
                if old != path and re.fullmatch(r"law-[0-9a-f]{64}\.sqlite", old.name):
                    old.unlink(missing_ok=True)
        return path, meta
    except Exception as exc:  # noqa: BLE001 - keep the verified research fallback available
        logging.getLogger(__name__).error(
            "Service edition unavailable: %s", type(exc).__name__
        )
        return database, describe(PINNED) | {"fallback": True}
