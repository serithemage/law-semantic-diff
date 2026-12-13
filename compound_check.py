"""Verify generated predicates independently at both timepoints, then report the amendment."""

import argparse
import json
from pathlib import Path

from astra_generate import MODEL
from compound_generate import PROMPT, ROOT
from dual_generate import digest
from lawdiff import compare, unique_keys, verify_versions

EXAMPLES = ROOT.parent / "examples"
REFERENCES = {
    "benefit": EXAMPLES / "benefit.json",
    "candidacy": EXAMPLES / "election/candidacy_2022.json",
    "grant": ROOT / "grant_reference.json",
    "local": EXAMPLES / "election/local_2022.json",
    "transition": EXAMPLES / "transition.json",
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)


def candidate(source, record):
    response = read(record)
    prompt = PROMPT.read_text(encoding="utf-8") + source.read_text(encoding="utf-8")
    if response["model"] != MODEL or response["prompt_sha256"] != digest(
        prompt.encode()
    ):
        raise ValueError("stale input, prompt or model")
    spec = json.loads(response["raw"], object_pairs_hook=unique_keys)
    if not isinstance(spec, dict) or spec.get("domain") != read(source)["domain"]:
        raise ValueError("missing spec or changed domain")
    return spec


def analyze(reference, spec):
    verdicts = verify_versions(reference, spec)
    errors = {
        side: {"candidate_only": v["gained"], "reference_only": v["lost"]}
        for side, v in verdicts.items()
        if not v["equivalent"]
    }
    return {
        "status": "mismatch" if errors else "equivalent",
        "errors": errors,
        "amendment": compare(spec),
    }


def run(files, export=None):
    results = {}
    for key, (source, record, reference) in files.items():
        try:
            spec = candidate(source, record)
            results[key] = analyze(read(reference), spec)
            if export and results[key]["status"] == "equivalent":
                with export.open("x", encoding="utf-8") as f:
                    json.dump(spec, f, ensure_ascii=False, indent=2)
                    f.write("\n")
        except (ValueError, KeyError, OSError, TypeError, RuntimeError) as exc:
            results[key] = {"status": "invalid", "error": str(exc)}
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=Path, default=ROOT / "runs")
    parser.add_argument("--case", choices=REFERENCES)
    parser.add_argument(
        "--export", type=Path, help="Write a verified single case to a new JSON file"
    )
    parser.add_argument(
        "--custom", type=Path, nargs=3, metavar=("INPUT", "RECORD", "REFERENCE")
    )
    args = parser.parse_args()
    if args.case and args.custom:
        parser.error("--case and --custom are mutually exclusive")
    if args.export and not (args.case or args.custom):
        parser.error("--export requires --case or --custom")
    refs = {args.case: REFERENCES[args.case]} if args.case else REFERENCES
    files = {
        key: (ROOT / "inputs" / f"{key}.json", args.records / f"{key}.json", ref)
        for key, ref in refs.items()
    }
    results = run({"custom": args.custom} if args.custom else files, args.export)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    statuses = {r["status"] for r in results.values()}
    if "invalid" in statuses:
        raise SystemExit(2)
    if "mismatch" in statuses:
        raise SystemExit(1)
