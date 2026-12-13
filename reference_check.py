"""Compare two frozen Astra models on explicitly aligned election facts."""

import json

import z3

from compound_check import read
from discover_check import load, require
from dual_generate import digest
from lawdiff import compare_predicates, compile_spec
from reference_graph import ROOT, SEED

DIR = ROOT / "references"


def compare_contexts(before, after):
    a, ab, old_a, new_a = compile_spec(before)
    b, bb, old_b, new_b = compile_spec(after)
    shared = {"registration_days", "is_resident", "is_citizen", "election_day_offset"}
    aliases = {
        "age_years": "age",
        "registered_from_roll_reference": "registered_since_roll_date",
    }
    require(
        set(a)
        == shared
        | set(aliases)
        | {"return_day", "official_overseas_dispatch", "returned_by_election"},
        "unmapped baseline field",
    )
    require(
        set(b)
        == shared
        | set(aliases.values())
        | {"days_before_election_at_return", "official_dispatch_return"},
        "unmapped expanded field",
    )
    for k in shared | set(aliases):
        require(
            before["domain"][k] == after["domain"][aliases.get(k, k)],
            f"domain mismatch: {k}",
        )
    require(
        before["domain"]["return_day"]
        == [-x for x in reversed(after["domain"]["days_before_election_at_return"])],
        "incompatible day ranges",
    )
    conditions = [
        *ab,
        *bb,
        *(a[k] == b[v] for k, v in aliases.items()),
        a["return_day"] == -b["days_before_election_at_return"],
        (b["official_dispatch_return"] == 1)
        == z3.And(a["official_overseas_dispatch"] == 1, a["returned_by_election"] == 1),
    ]
    variables = {**a, **b}
    coverage = z3.Solver()
    coverage.add(*conditions)
    require(coverage.check() == z3.sat, "empty aligned domain")
    return {
        "before": compare_predicates(variables, conditions, old_a, old_b),
        "after": compare_predicates(variables, conditions, new_a, new_b),
    }


def summarize(doc):
    return {
        "fields": len(doc["fields"]),
        "references": len(doc["references"]),
        "external": sorted(
            {r["target"] for r in doc["references"] if r["status"] == "external"}
        ),
        "unresolved": doc["unresolved"],
    }


def report():
    base, _ = load(SEED, ROOT / "discovery/runs/local.json")
    expanded, delta = load(DIR / "context.txt", DIR / "astra.json")
    graph = read(DIR / "graph.json")
    require(
        graph["context_sha256"] == digest((DIR / "context.txt").read_bytes()),
        "graph and model context differ",
    )
    return {
        "baseline": summarize(base),
        "expanded": summarize(expanded),
        "uncollected": [
            edge["to"] for edge in graph["edges"] if edge["status"] != "included"
        ],
        "effect_of_context": compare_contexts(base["spec"], expanded["spec"]),
        "amendment": delta,
    }


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, indent=2))
