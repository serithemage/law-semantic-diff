"""Fetch public fields only. Credentials go to curl on stdin and never into the archive."""

import argparse
import json
import os
import subprocess
import time
import xml.etree.ElementTree as ET
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from urllib.parse import urlencode

PIN = "325ccb98a77793892148cff3916654fc328e0219"


def api(endpoint, **params):
    secret = os.environ["LAW_OC"].strip()
    if not secret:
        raise ValueError("missing LAW_OC")
    if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        # The Lambda Python runtime need not include the curl executable.
        query = urlencode({"OC": secret, "type": "XML", **params})
        for attempt in range(3):
            connection = HTTPSConnection("www.law.go.kr", timeout=45)
            try:
                connection.request("GET", f"/DRF/{endpoint}.do?{query}")
                response = connection.getresponse()
                if response.status == 200:
                    return ET.fromstring(response.read())
                # The service answered 404 to valid list requests on 2026-12-23 and
                # 12-26, so 404 is retried like a server error. It still ends the run.
                if response.status < 500 and response.status not in (404, 429):
                    raise ValueError(f"Law API HTTP {response.status}")
            except (HTTPException, OSError):
                pass
            finally:
                connection.close()
            time.sleep(2**attempt)
        raise OSError("Law API unavailable")
    cmd = [
        "curl",
        "-fsS",
        "--max-time",
        "60",
        "--retry",
        "2",
        "-G",
        "--data-urlencode",
        "OC@-",
        "--data-urlencode",
        "type=XML",
    ]
    for key, value in params.items():
        cmd.extend(["--data-urlencode", f"{key}={value}"])
    cmd.append(f"https://www.law.go.kr/DRF/{endpoint}.do")
    data = subprocess.run(
        cmd, input=secret.encode(), capture_output=True, check=True
    ).stdout
    return ET.fromstring(data)


def count(root):
    if not (root.findtext("totalCnt") or "").isdigit():
        # Never log a raw upstream response. It can echo caller details.
        reason = " ".join(root.itertext())
        if "IP" in reason.upper() and "등록" in reason:
            raise ValueError("Law API rejected source IP/domain registration")
        if "사용자" in reason and "검증" in reason:
            raise ValueError("Law API rejected user verification")
        if "초과" in reason:
            raise ValueError("Law API limit exceeded")
        raise ValueError(
            "Inventory unavailable. Check LAW_OC, registered IP and API status."
        )
    return int(root.findtext("totalCnt"))


def upcoming():
    """List promulgated versions that are not yet in force. One promulgation can
    take effect on several dates, so the key is law ID, serial and effective date."""
    rows = {}
    seen = 0
    page = 1
    expected = None
    while True:
        root = api("lawSearch", target="eflaw", nw=2, display=100, page=page)
        total = count(root)
        if expected is not None and expected != total:
            raise ValueError("upcoming inventory changed while paging")
        expected = total
        found = root.findall("law")
        if total and not found:
            raise ValueError("empty page")
        for law in found:
            if law.findtext("현행연혁코드") != "시행예정":
                raise ValueError("unexpected status")
            row = {
                k: (law.findtext(k) or "").strip()
                for k in [
                    "법령ID",
                    "법령일련번호",
                    "법령명한글",
                    "시행일자",
                    "공포일자",
                    "제개정구분명",
                ]
            }
            key = "-".join(row[k] for k in ("법령ID", "법령일련번호", "시행일자"))
            if not all(part.isdigit() for part in key.split("-")):
                raise ValueError("invalid upcoming record")
            if rows.setdefault(key, row) != row:
                raise ValueError("conflicting upcoming record")
            seen += 1
        if page * 100 >= total:
            break
        page += 1
        time.sleep(0.15)
    if seen != total:
        raise ValueError((seen, total))
    return rows


def inventory():
    rows = {}
    page = 1
    expected = None
    while True:
        root = api("lawSearch", target="law", nw=3, display=100, page=page)
        total = count(root)
        if expected is not None and expected != total:
            raise ValueError("inventory changed while paging")
        expected = total
        if not root.findall("law"):
            raise ValueError("empty page")
        for law in root.findall("law"):
            if law.findtext("현행연혁코드") != "현행":
                raise ValueError("unexpected status")
            row = {
                k: (law.findtext(k) or "").strip()
                for k in [
                    "법령ID",
                    "법령일련번호",
                    "법령명한글",
                    "법령약칭명",
                    "시행일자",
                    "공포일자",
                    "법령구분명",
                    "소관부처명",
                ]
            }
            if row["법령ID"] in rows:
                raise ValueError("duplicate law ID")
            rows[row["법령ID"]] = row
        if page * 100 >= total:
            break
        page += 1
        time.sleep(0.15)
    if len(rows) != total:
        raise ValueError((len(rows), total))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = inventory()
    args.output.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n")
    print(len(rows))
