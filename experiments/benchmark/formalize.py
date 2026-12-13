"""Extract inclusive age thresholds locally and verify both against a reviewed spec."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from lawdiff import compare, unique_keys


def draft(raw):
    raw = raw.strip()
    if raw.startswith("```json") and raw.endswith("```"):
        raw = raw[7:-3]
    ages = json.loads(raw, object_pairs_hook=unique_keys)
    if (
        not isinstance(ages, dict)
        or set(ages) != {"before", "after"}
        or not all(type(age) is int and 0 <= age <= 120 for age in ages.values())
    ):
        raise ValueError("expected two integer ages in 0..120")
    return {
        "domain": {"age": [0, 120]},
        **{k: ["age", ">=", v] for k, v in ages.items()},
    }


def verify(candidate, reference):
    if reference["domain"] != candidate["domain"]:
        raise ValueError("domain mismatch")
    compare(reference)
    for side in ["before", "after"]:
        result = compare(
            {**reference, "before": reference[side], "after": candidate[side]}
        )
        if not result["equivalent"]:
            raise ValueError(f"{side} mismatch against reference: {result}")
    return candidate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--record", type=Path)
    args = parser.parse_args()
    try:
        source = args.source.read_bytes()
        digest = hashlib.sha256(source).hexdigest()
        if args.replay:
            record = json.loads(args.replay.read_text(), object_pairs_hook=unique_keys)
            if record["sha256"] != digest:
                raise ValueError("source changed, regenerate the model output")
            raw = record["response"]
        else:
            raw = subprocess.run(
                ["swift", str(Path(__file__).with_name("extract.swift"))],
                input=source,
                stdout=subprocess.PIPE,
                check=True,
                timeout=120,
            ).stdout.decode()
        reference = json.loads(
            args.reference.read_text(), object_pairs_hook=unique_keys
        )
        candidate = verify(draft(raw), reference)
        if args.record:
            with args.record.open("x", encoding="utf-8") as f:
                json.dump({"sha256": digest, "response": raw}, f, indent=2)
                f.write("\n")
        print(json.dumps(candidate, indent=2))
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
