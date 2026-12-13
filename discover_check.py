"""Validate evidence and execute a schema inferred from Korean statutory text."""

import argparse
import json
import re
from pathlib import Path

from astra_generate import MODEL
from compound_check import read
from discover_generate import PROMPT
from dual_generate import digest
from lawdiff import compare, unique_keys


def require(condition, message):
    if not condition:
        raise ValueError(message)


def require_text(value):
    require(isinstance(value, str) and value.strip(), "missing text")


def validate(source, doc):
    require(
        isinstance(doc, dict)
        and set(doc) == {"fields", "references", "unresolved", "spec"},
        "invalid envelope",
    )
    fields, refs, notes, spec = (
        doc[k] for k in ("fields", "references", "unresolved", "spec")
    )
    require(
        isinstance(fields, dict) and isinstance(refs, list) and isinstance(notes, list),
        "invalid metadata",
    )
    for note in notes:
        require_text(note)
    for name, f in fields.items():
        require(re.fullmatch("[a-z][a-z0-9_]*", name), f"bad name {name}")
        require(
            isinstance(f, dict) and f.get("type") in ("integer", "boolean"),
            f"bad type {name}",
        )
        for k in ("meaning", "basis", "quote"):
            require_text(f.get(k))
        require(f["quote"] in source, f"missing field evidence {name}")
    for r in refs:
        require(
            isinstance(r, dict) and r.get("status") in ("external", "included"),
            "bad reference status",
        )
        require_text(r.get("target"))
        require_text(r.get("quote"))
        require(r["quote"] in source, f"missing reference evidence {r['target']}")
    if spec is None:
        require(notes, "abstention must have a reason")
        return None
    require(
        isinstance(spec, dict)
        and isinstance(spec.get("domain"), dict)
        and fields.keys() == spec["domain"].keys(),
        "fields/domain mismatch",
    )
    for name, f in fields.items():
        if f["type"] == "boolean":
            require(spec["domain"][name] == [0, 1], f"invalid boolean {name}")
    return compare(spec)


def load(text, record):
    source = text.read_text(encoding="utf-8")
    raw = read(record)
    require(
        raw["model"] == MODEL
        and raw["prompt_sha256"]
        == digest((PROMPT.read_text(encoding="utf-8") + source).encode()),
        "stale input or prompt",
    )
    doc = json.loads(raw["raw"], object_pairs_hook=unique_keys)
    delta = validate(source, doc)
    return doc, delta


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text", type=Path)
    parser.add_argument("record", type=Path)
    parser.add_argument("--export", type=Path)
    args = parser.parse_args()
    try:
        doc, delta = load(args.text, args.record)
        print(
            json.dumps(
                {"model_output": doc, "amendment": delta}, ensure_ascii=False, indent=2
            )
        )
        if delta is None:
            raise SystemExit(3)
        if args.export:
            with args.export.open("x", encoding="utf-8") as f:
                json.dump(doc["spec"], f, ensure_ascii=False, indent=2)
                f.write("\n")
    except (ValueError, TypeError, RuntimeError, OSError, KeyError) as exc:
        parser.error(str(exc))
