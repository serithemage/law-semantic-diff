"""Distinguish structural dependencies, Boolean influence and concrete amendments."""

import argparse
import json
from collections import deque
from pathlib import Path

from astra_generate import MODEL
from compound_check import read
from discover_check import load
from dual_generate import digest
from lawdiff import compare_predicates, compile_spec, unique_keys
from slice_sources import ROOT


def direct(node):
    if isinstance(node, dict):
        if "ref" in node:
            yield node["ref"]
        else:
            for child in node.values():
                yield from direct(child)
    elif isinstance(node, list):
        for child in node:
            yield from direct(child)


def paths(rules, target):
    """One shortest chain per reachable rule. Input has already passed compilation."""
    queue = deque([[name] for name in direct(target)])
    found = {}
    while queue:
        path = queue.popleft()
        key = path[-1]
        if key not in found:
            found[key] = path
            queue.extend([*path, child] for child in direct(rules[key]))
    return found


def compile_target(domain, rules, target):
    variables, bounds, formula, _ = compile_spec(
        {"domain": domain, "rules": rules, "before": target, "after": target}
    )
    return variables, bounds, formula


def analyze(domain, rules, targets, changes=None):
    if not isinstance(rules, dict) or not isinstance(targets, dict) or not targets:
        raise ValueError("expected rules and nonempty targets")
    if changes is None:
        changes = {}
    if not isinstance(changes, dict) or changes.keys() - rules.keys():
        raise ValueError("changes must replace existing named rules")
    results = {}
    for name, target in targets.items():
        variables, bounds, base = compile_target(domain, rules, target)
        field = next(iter(domain))
        minimum = domain[field][0]
        chains = paths(rules, target)
        active = {}
        masked = []
        for key in chains:
            # Force every occurrence of this named predicate to the same truth value.
            false, true = [
                compile_target(domain, {**rules, key: [field, op, minimum]}, target)[2]
                for op in ("<", ">=")
            ]
            influence = compare_predicates(variables, bounds, false, true)
            if influence["equivalent"]:
                masked.append(key)
            else:
                active[key] = {
                    "path": chains[key],
                    "positive": influence["gained"],
                    "negative": influence["lost"],
                }
        entry = {
            "influential": active,
            "masked": masked,
            "unreachable": sorted(rules.keys() - chains.keys()),
        }
        if changes:
            _, _, revised = compile_target(domain, {**rules, **changes}, target)
            entry["amendment"] = compare_predicates(variables, bounds, base, revised)
        results[name] = entry
    return results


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
