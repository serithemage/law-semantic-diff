"""Scheduled update in a dedicated Lambda. No credentials in return values."""

import os
import tempfile
from pathlib import Path

from .refresh import refresh


def handler(event, context):
    import boto3

    client = boto3.client("s3")
    bucket = os.environ["LAW_EDITION_BUCKET"]
    try:
        os.environ["LAW_OC"] = boto3.client("ssm").get_parameter(
            Name="/lawdiff/refresh/oc", WithDecryption=True
        )["Parameter"]["Value"]
        with tempfile.TemporaryDirectory() as directory:
            manifest = refresh(client, bucket, Path(directory))
        print("Verified", manifest["version"], manifest["checked_at"])
        return {k: v for k, v in manifest.items() if k != "history"}
    finally:
        os.environ.pop("LAW_OC", None)
