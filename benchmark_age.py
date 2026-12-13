"""Score saved responses or run the on-device age extractor."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from formalize import draft
from lawdiff import compare

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "benchmark"
MODEL = ROOT / "extract.swift"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def reference(old, new):
    return {
        "domain": {"age": [0, 120]},
        "before": ["age", ">=", old],
        "after": ["age", ">=", new],
    }


def assess(gold, raw):
    try:
        candidate = draft(raw)
    except ValueError:
        return "invalid", {}
    errors = {}
    for side in ("before", "after"):
        delta = compare({**gold, "before": gold[side], "after": candidate[side]})
        if not delta["equivalent"]:
            errors[side] = delta["gained"] or delta["lost"]
    return ("wrong" if errors else "correct"), errors


def check_solver(old, new):
    result = compare(reference(old, new))
    for key, a, b in [("gained", new, old), ("lost", old, new)]:
        expected = {age for age in range(121) if a <= age < b}
        witness = result[key]
        if (witness is None) != (not expected) or (
            witness and witness["age"] not in expected
        ):
            raise ValueError(f"unexpected {key} witness {witness} for {old}->{new}")


def witness_counts(old, new, raw):
    """Count valid, expected and reported directional witnesses per input."""
    try:
        result = compare(draft(raw))
    except ValueError:
        return 0, int(old != new), 0
    valid = reported = 0
    for key, a, b in [("gained", new, old), ("lost", old, new)]:
        if result[key] is not None:
            reported += 1
            valid += int(a <= result[key]["age"] < b)
    return valid, int(old != new), reported


def mutations(old, new):
    detected = 0
    for side in ["before", "after"]:
        for offset in [-1, 1]:
            modified = {"before": old, "after": new}
            modified[side] += offset
            status, errors = assess(reference(old, new), json.dumps(modified))
            target = min(modified[side], old if side == "before" else new)
            detected += int(status == "wrong" and errors == {side: {"age": target}})
    return detected


def infer(text):
    try:
        return subprocess.run(
            ["swift", str(MODEL)],
            input=text.encode(),
            capture_output=True,
            timeout=120,
            check=True,
        ).stdout.decode()
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"model execution failed: {exc}") from exc


def run(cases, record, live=False):
    if record["extractor"] != digest(MODEL.read_bytes()):
        raise ValueError("extractor changed")
    results = {}
    detected = 0
    valid = expected = reported = 0
    for key, _, old, new, long, short in cases:
        check_solver(old, new)
        detected += mutations(old, new)
        for style, text in [("long", long), ("short", short)]:
            name = key + "/" + style
            fingerprint = digest(text.encode())
            if live:
                record["responses"][name] = {"source": fingerprint, "raw": infer(text)}
            item = record["responses"][name]
            if item["source"] != fingerprint:
                raise ValueError(f"source changed: {name}")
            status, errors = assess(reference(old, new), item["raw"])
            hits, needed, found = witness_counts(old, new, item["raw"])
            valid += hits
            expected += needed
            reported += found
            results[name] = status
            print(name, status, errors or "", flush=True)
    print(
        f"correct {list(results.values()).count('correct')}/{len(results)}, invalid {list(results.values()).count('invalid')}, wrong {list(results.values()).count('wrong')}"
    )
    print(
        f"valid witnesses {valid}/{expected} expected, {reported - valid} incorrect reports"
    )
    print(f"mutation witnesses {detected}/{4 * len(cases)}")
    return results, detected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", type=Path, metavar="NEW_FILE")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    cases = json.loads((DATA / "cases.json").read_text())
    if args.live:
        record = {"extractor": digest(MODEL.read_bytes()), "responses": {}}
    else:
        record = json.loads((DATA / "baseline.json").read_text())
    results, detected = run(cases, record, bool(args.live))
    if args.live:
        with args.live.open("x") as f:
            json.dump(record, f, indent=2, ensure_ascii=False)
            f.write("\n")
    if args.check and (
        len(cases) != 8
        or len(results) != 16
        or detected != 32
        or any(
            status != "correct" and name != "candidate/short"
            for name, status in results.items()
        )
    ):
        raise SystemExit("benchmark regression")


if __name__ == "__main__":
    main()
