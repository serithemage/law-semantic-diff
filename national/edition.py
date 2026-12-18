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


def catalog():
    bucket = os.getenv("LAW_EDITION_BUCKET")
    if not bucket:
        return {PINNED["as_of"]: PINNED}
    response = storage().get_object(Bucket=bucket, Key="current.json")
    current = json.loads(response["Body"].read())
    return {
        **current.get("history", {}),
        current["as_of"]: {k: v for k, v in current.items() if k != "history"},
    }


def materialize(database, manifests, folder=Path("/tmp")):
    """Only use exact snapshots. Never substitute a fallback for historical queries."""
    folder = folder / "lawdiff-editions"
    folder.mkdir(exist_ok=True, mode=0o700)
    paths = []
    for manifest in manifests:
        if manifest["version"] == PINNED["version"]:
            paths.append(database)
            continue
        sha = manifest["sha256"]
        if not re.fullmatch("[0-9a-f]{64}", sha):
            raise ValueError("Invalid service digest")
        paths.append(folder / f"law-{sha}.sqlite")
    # Lambda processes one invocation per sandbox. Keep both requested files.
    for old in folder.glob("law-*.sqlite"):
        if old not in paths and re.fullmatch(r"law-[0-9a-f]{64}\.sqlite", old.name):
            old.unlink(missing_ok=True)
    for manifest, path in zip(manifests, paths, strict=True):
        if path != database and not path.is_file():
            download(storage(), os.environ["LAW_EDITION_BUCKET"], manifest, path)
    return paths


def select(database, folder=Path("/tmp")):
    if not os.getenv("LAW_EDITION_BUCKET"):
        return database, describe(PINNED)
    try:
        manifest = next(reversed(catalog().values()))
        return materialize(database, [manifest], folder)[0], describe(manifest)
    except Exception as exc:  # noqa: BLE001 - keep the verified research fallback available
        logging.getLogger(__name__).error(
            "Service edition unavailable: %s", type(exc).__name__
        )
        return database, describe(PINNED) | {"fallback": True}
