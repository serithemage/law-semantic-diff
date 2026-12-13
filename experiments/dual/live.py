"""Generate and compare one unseen Korean minimum-age amendment locally."""

import argparse
import json
from pathlib import Path

from experiments.dual.check import differences, native, parse
from experiments.dual.generate import GUIDED, SCRIPT, STRUCTURED, infer

MODES = {"direct": SCRIPT, "guided": GUIDED, "structured": STRUCTURED}


def check(source, mode, interpret):
    rows = {
        lang: infer("live", source, lang, script)
        for lang, script in [("json", SCRIPT), ("catala", MODES[mode])]
    }
    try:
        left, _ = parse("json", rows["json"].get("raw"))
        right, text = parse("catala", rows["catala"].get("raw"))
    except (ValueError, TypeError) as exc:
        return {"status": "invalid", "reason": str(exc), "rows": rows}, 2
    if interpret:
        native(text, right)
    delta = differences(left, right)
    return {
        "status": "disagree" if delta else "equivalent",
        "witness": delta,
        "rows": rows,
    }, int(bool(delta))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--mode", choices=MODES, default="structured")
    parser.add_argument("--native", action="store_true")
    args = parser.parse_args()
    source = args.source.read_text(encoding="utf-8").strip()
    if not source:
        parser.error("empty input")
    report, status = check(source, args.mode, args.native)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    raise SystemExit(status)
