"""Capture pinned legalize-kr excerpts, not a time-travel reconstruction."""

import json
import re
import subprocess
from pathlib import Path

from dual_generate import digest

ROOT = Path(__file__).resolve().parent / "slicing"
REVISIONS = {
    "vote_old": ("공직선거법", 15, "d8ba43135e3945504cd8c45728a49f1fc34e94ff"),
    "vote_new": ("공직선거법", 15, "a837d0b723b31d713e0c22866a2c16f28518ee7e"),
    "party_old": ("정당법", 22, "f68a7a3d2ce4b5361c11cc3e531ee26b3c3aa3ae"),
    "party_new": ("정당법", 22, "f52bf22acae74db59e442d8ee77a9f719947da37"),
}


def capture(law, number, rev):
    url = f"https://raw.githubusercontent.com/legalize-kr/legalize-kr/{rev}/kr/{law}/법률.md"
    data = subprocess.run(
        ["curl", "-fsSL", "--retry", "2", "--max-time", "40", url],
        capture_output=True,
        check=True,
    ).stdout
    text = data.decode()
    if f"제목: {law}\n" not in text:
        raise ValueError("unexpected law")
    header = re.search(
        rf"^##### 제{number}조 .*?\n\n\*\*①\*\* (.+?\.) ", text, re.MULTILINE
    )
    if not header:
        raise ValueError("article format changed")
    return {
        "url": url,
        "sha256": digest(data),
        "law": law,
        "article": number,
        "paragraph": 1,
        "first_sentence": header[1],
    }


if __name__ == "__main__":
    print(
        json.dumps(
            {k: capture(*v) for k, v in REVISIONS.items()}, ensure_ascii=False, indent=2
        )
    )
