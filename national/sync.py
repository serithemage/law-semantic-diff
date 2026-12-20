"""Select official current versions and cache only their operative article text."""

import argparse
import json
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .collect import api

HEAD = re.compile(r"^##### 제(\d+)조(의\d+)?(?:[ \t]+(.*))?$", re.MULTILINE)


def markdown(text):
    body = text.split("\n---\n", 1)[1].split("\n## 부칙", 1)[0]
    headers = list(HEAD.finditer(body))
    rows = []
    for i, h in enumerate(headers):
        stop = headers[i + 1].start() if i + 1 < len(headers) else len(body)
        content = re.sub(r"^#+ .*", "", body[h.end() : stop], flags=re.MULTILINE)
        rows.append(
            [
                h[1] + (h[2] or ""),
                (h[3] or "").strip("()"),
                content.replace("**", "").strip(),
            ]
        )
    return rows


def official(row):
    root = api(
        "lawService", target="eflaw", MST=row["법령일련번호"], efYd=row["시행일자"]
    )
    if (
        root.findtext("기본정보/법령ID") != row["법령ID"]
        or root.findtext("기본정보/시행일자") != row["시행일자"]
    ):
        raise ValueError("version mismatch")
    rows = []
    for e in root.findall("조문/조문단위"):
        if e.findtext("조문여부") != "조문" and e.findtext("조문번호") != "0":
            continue
        branch = e.findtext("조문가지번호")
        no = str(int(e.findtext("조문번호"))) + (
            "의" + str(int(branch)) if branch and int(branch) else ""
        )
        title = e.findtext("조문제목", "")
        lines = [
            x.text.strip()
            for x in e.iter()
            if x.tag in {"조문내용", "항내용", "호내용", "목내용"} and x.text
        ]
        body = "\n".join(lines)
        prefix = "제" + no.replace("의", "조의") + ("" if "의" in no else "조")
        body = body.removeprefix(prefix).strip().removeprefix("(" + title + ")").strip()
        # The effective-date response repeats the version date on every article.
        # Only 조문변경여부 tells which articles take effect with this version.
        rows.append(
            [
                no,
                title,
                body,
                (e.findtext("조문시행일자") or "").strip(),
                (e.findtext("조문변경여부") or "").strip(),
            ]
        )
    if not rows:
        raise ValueError("no article")
    return rows


def split(rows):
    """Keep text rows in the shape the graph builder reads. Dates travel beside them."""
    dates = {r[0]: list(r[3:5]) for r in rows if len(r) >= 5 and (r[3] or r[4])}
    return [list(r[:3]) for r in rows], dates


def upcoming(listing, stored, limit=200):
    """Fetch upcoming versions that are not stored yet. A bounded batch keeps the
    daily run short. Versions beyond the batch or with errors stay without text."""
    result = {}
    todo = []
    for key, row in listing.items():
        if stored.get(key, {}).get("status") == "collected":
            result[key] = {**row, "status": "collected", "rows": stored[key]["rows"]}
        else:
            todo.append(key)
            result[key] = {**row, "status": "pending", "rows": []}
    # Earlier failures go last so that they cannot starve untried versions.
    todo.sort(key=lambda key: stored.get(key, {}).get("status") == "failed")

    def fetch(key):
        try:
            rows = official(listing[key])
            if any(len(r) < 5 for r in rows):
                raise ValueError("no article dates")
            # Unmarked articles are kept and reported as unknown, never guessed.
            result[key]["rows"] = [list(r[:5]) for r in rows if r[4] != "N"]
            result[key]["status"] = "collected"
        except (
            ValueError,
            TypeError,
            OSError,
            subprocess.SubprocessError,
            ET.ParseError,
        ) as exc:
            result[key]["status"] = "failed"
            print("upcoming review", key, type(exc).__name__, flush=True)
        time.sleep(0.25)

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(fetch, todo[:limit]))
    return result


def sync(folder):
    laws = json.loads((folder / "list.json").read_text())
    cache = folder / "cache"
    cache.mkdir(exist_ok=True)
    for p in (folder / "kr").rglob("*.md"):
        text = p.read_text()
        lid = re.search(r"^법령ID: ['\"]?(\d+)", text, re.MULTILINE)[1]
        if lid not in laws:
            continue
        row = laws[lid]
        mst = re.search(r"^법령MST: (\d+)", text, re.MULTILINE)[1]
        if (
            mst != row["법령일련번호"]
            or "시행일자: " + format_date(row["시행일자"]) not in text[:800]
        ):
            continue
        rows = markdown(text)
        if rows and all(r[2] for r in rows) and len({r[0] for r in rows}) == len(rows):
            save(cache, lid, row, "git", rows)
    todo = []
    for lid, row in laws.items():
        path = cache / (lid + ".json")
        if not path.exists():
            todo.append((lid, row))
            continue
        data = json.loads(path.read_text())
        if (data[2] == "eflaw" or all(r[2] for r in data[3])) and data[:2] == [
            row["법령일련번호"],
            row["시행일자"],
        ]:
            continue
        todo.append((lid, row))
    print("refresh", len(todo), flush=True)

    failures = []

    def refresh(item):
        lid, row = item
        try:
            save(cache, lid, row, "eflaw", *split(official(row)))
        except (
            ValueError,
            TypeError,
            OSError,
            subprocess.SubprocessError,
            ET.ParseError,
        ) as exc:
            failures.append(lid)
            print("review", lid, type(exc).__name__, flush=True)
        time.sleep(0.25)

    with ThreadPoolExecutor(max_workers=3) as pool:
        for i, _ in enumerate(pool.map(refresh, todo)):
            if i % 50 == 0:
                print("progress", i, flush=True)

    if failures:
        raise RuntimeError(f"Unresolved law IDs: {failures}")


def format_date(s):
    return f"{s[:4]}-{s[4:6]}-{s[6:]}"


def save(cache, lid, row, source, rows, dates=None):
    data = [row["법령일련번호"], row["시행일자"], source, rows, dates or {}]
    (cache / (lid + ".json")).write_text(json.dumps(data, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    sync(parser.parse_args().folder)
