"""Replay the age tests in articles 15 and 16 of the Public Official Election Act."""

import json
from pathlib import Path

from lawdiff import compare, unique_keys

ROOT = Path(__file__).resolve().parents[1] / "examples" / "election"

# Expected changes transcribed separately from the official amendment summaries.
CASES = [
    ("vote_2020", None, "2020 제15조 제1항 본문", [18]),
    ("candidacy_2022", 1, "2022 대통령", []),
    ("candidacy_2022", 2, "2022 국회의원", list(range(18, 25))),
    ("candidacy_2022", 3, "2022 지방의원·단체장", list(range(18, 25))),
]


def replay(spec, paragraph):
    domain = {"age": [0, 120]}
    if paragraph is not None:
        domain["paragraph"] = [1, 3]
    if spec["domain"] != domain:
        raise ValueError("unexpected replay domain")
    changes = {"gained": [], "lost": []}
    for age in range(121):
        point = {"age": [age, age]}
        if paragraph is not None:
            point["paragraph"] = [paragraph, paragraph]
        result = compare({**spec, "domain": point})
        for key, ages in changes.items():
            if result[key] is not None:
                ages.append(age)
    return changes


def check():
    failed = []
    for name, paragraph, label, ages in CASES:
        spec = json.loads(
            (ROOT / f"{name}.json").read_text(encoding="utf-8"),
            object_pairs_hook=unique_keys,
        )
        actual = replay(spec, paragraph)
        expected = {"gained": ages, "lost": []}
        print(label, actual)
        if actual != expected:
            failed.append(f"{label} expected {expected}, got {actual}")
    return failed


if __name__ == "__main__":
    errors = check()
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"PASS {len(CASES) * 121} cases")
