"""Distinguish structural dependencies, Boolean influence and concrete amendments."""

import argparse
import json
from pathlib import Path

from experiments.discovery.check import load
from experiments.slicing.sources import ROOT
from lawdiff import unique_keys
from lawdiff.generation import MODEL
from lawdiff.io import digest, read
from lawdiff.slicing import analyze


def party():
    raw = read(ROOT / "astra.json")
    prompt = (ROOT / "prompt.txt").read_bytes() + (ROOT / "sources.json").read_bytes()
    if raw["model"] != MODEL or raw["prompt_sha256"] != digest(prompt):
        raise ValueError("stale model output")
    data = json.loads(raw["raw"], object_pairs_hook=unique_keys)
    return analyze(data["domain"], data["rules"], data["targets"], data["changes"])


def local():
    folder = ROOT.parent / "references"
    doc, _ = load(folder / "context.txt", folder / "astra.json")
    spec = doc["spec"]
    rules = spec["rules"]
    domain = spec["domain"]
    windows = {
        "all_dates": domain["election_day_offset"],
        "before_effect": [domain["election_day_offset"][0], -1],
        "from_effect": [0, domain["election_day_offset"][1]],
    }
    results = {}
    for name, window in windows.items():
        limited = {**domain, "election_day_offset": window}
        # The slice follows the enacted version. Replay only the age change separately.
        item = analyze(limited, rules, {"local": spec["after"]})["local"]
        prior = {**rules, "new_age_requirement": rules["old_age_requirement"]}
        item["amendment"] = analyze(
            limited,
            prior,
            {"local": spec["after"]},
            {"new_age_requirement": rules["new_age_requirement"]},
        )["local"]["amendment"]
        results[name] = item
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, nargs="?")
    args = parser.parse_args()
    if args.file:
        model = read(args.file)
        report = analyze(
            model["domain"], model["rules"], model["targets"], model.get("changes")
        )
    else:
        report = {"party": party(), "local": local()}
    print(json.dumps(report, ensure_ascii=False, indent=2))
