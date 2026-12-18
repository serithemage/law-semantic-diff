"""Run fixed examples, boundary properties, mutation tests and model replays offline."""

from collections import Counter
from itertools import product

import z3

from experiments.compound.check import REFERENCES, ROOT, candidate
from experiments.compound.mutations import measure
from experiments.cross_model.check import DIR, replay
from lawdiff import compile_spec, verify_versions
from lawdiff.io import digest, read

from . import oracle
from .evaluation import audit, load, regress
from .intake import HERE, IMPACT, approved_cases, require, source_hash


def compile_at(spec):
    variables, _, before, after = compile_spec(spec)

    def at(point):
        args = [(v, z3.IntVal(point[k])) for k, v in variables.items()]
        pair = [z3.simplify(z3.substitute(expr, *args)) for expr in (before, after)]
        require(
            all(z3.is_true(x) or z3.is_false(x) for x in pair), "not a ground decision"
        )
        return [z3.is_true(x) for x in pair]

    return at


def boundaries(spec):
    """Use every interval endpoint and both neighbours of each comparison."""
    values = {k: {lo, hi} for k, (lo, hi) in spec["domain"].items()}

    def visit(node):
        match node:
            case [str(k), str(), int(n)]:
                lo, hi = spec["domain"][k]
                values[k].update(x for x in (n - 1, n, n + 1) if lo <= x <= hi)
            case list():
                for child in node:
                    visit(child)
            case dict():
                for child in node.values():
                    visit(child)

    visit(spec)
    for point in product(*(sorted(v) for v in values.values())):
        yield dict(zip(values, point, strict=True))


def run(impact_file=None, folder=HERE / "approved", online=False, amendments=()):
    approved = dict(approved_cases(folder, online))
    outputs = {}
    for file in amendments:
        outputs |= read(file)
    unresolved = []
    baseline = read(HERE / "baseline.json")
    require(not baseline.keys() & approved.keys(), "case name collision")
    impact = read(impact_file or IMPACT / "results.json")
    errors = []
    compiled = {}
    checks = {}
    for name, path in REFERENCES.items():
        source = ROOT / "inputs" / f"{name}.json"
        record = ROOT / "runs" / f"{name}.json"
        ref = read(path)
        proposal = candidate(source, record)
        old, new = compile_at(ref), compile_at(proposal)
        compiled[name] = old, new
        delta = verify_versions(ref, proposal)
        for side, result in delta.items():
            if not result["equivalent"]:
                errors.append({"case": name, "side": side, "counterexample": result})
        tested = 0
        for point in boundaries(ref):
            tested += 1
            expected = oracle.expected(name, point)
            if old(point) != expected or new(point) != expected:
                errors.append(
                    {
                        "case": name,
                        "input": point,
                        "oracle": expected,
                        "reference": old(point),
                        "model": new(point),
                    }
                )
                break
        detected, masked = measure(proposal)
        checks[name] = {
            "inputs": tested,
            "mutations_detected": detected,
            "equivalent_mutations": masked,
            "model": read(record)["model"],
            "source_sha256": digest(source.read_bytes()),
            "record_sha256": digest(record.read_bytes()),
            "reference_sha256": digest(path.read_bytes()),
        }
    for key, test in (baseline | approved).items():
        source_hash(test)
        if test["case"] == "amendment":
            require(
                key in approved or load()[test["id"]]["split"] == "development",
                "evaluation cases need an approved counterexample",
            )
            expected, actual, current = regress(test, outputs)
            if actual != expected:
                (errors if current else unresolved).append(
                    {"id": key, "expected": expected, "actual": actual}
                )
        elif test["case"] == "impact":
            actual = impact["results"][test["article"]]["status"]
            if actual != test["status"]:
                errors.append({"id": key, "expected": test["status"], "actual": actual})
        else:
            ref, model = compiled[test["case"]]
            expected = [test["before"], test["after"]]
            point = test["input"]
            if ref(point) != expected or model(point) != expected:
                errors.append(
                    {
                        "id": key,
                        "input": point,
                        "expected": expected,
                        "reference": ref(point),
                        "model": model(point),
                    }
                )
    models = replay(DIR / "astra.jsonl")
    scores = {}
    for lang, model_name in [
        ("json", "gpt-6.3-astra-json"),
        ("catala", "apple-structured-catala"),
    ]:
        scores[model_name] = dict(
            Counter(
                "invalid"
                if "error" in row["reference"][lang]
                else "wrong"
                if row["reference"][lang]
                else "correct"
                for row in models.values()
            )
        )
    if models != read(DIR / "report.json"):
        errors.append({"case": "cross_model", "reason": "replay drift"})
    if sum(c["mutations_detected"] for c in checks.values()) < 19:
        errors.append(
            {"case": "mutations", "reason": "fewer than 19 boundary errors detected"}
        )
    return {
        "baseline_sha256": digest((HERE / "baseline.json").read_bytes()),
        "baseline_cases": len(baseline),
        "boundary_inputs": sum(x["inputs"] for x in checks.values()),
        "mutations_detected": sum(x["mutations_detected"] for x in checks.values()),
        "approved_ids": sorted(approved),
        "approved_cases": len(approved),
        "approval_rechecked": online and bool(approved),
        "impact_source": "replay" if impact_file else "saved",
        "amendment_cases": audit(),
        "amendments_replayed": sorted(outputs),
        "amendments_awaiting_replay": unresolved,
        "age_model_scores": scores,
        "compound": checks,
        "errors": errors,
    }
