"""Compare inferred rules after explicit, post-generation field alignment."""

import json

from experiments.compound.check import analyze, read
from experiments.discovery.check import load, require
from experiments.discovery.generate import ROOT

LOCAL = ROOT.parents[1] / "examples/election/local_2022.json"


def translate(node, mapping):
    if isinstance(node, dict):
        return {k: translate(v, mapping) for k, v in node.items()}
    if isinstance(node, list):
        match node:
            case [str(field), str(op), int(n)]:
                target = mapping[field]
                if isinstance(target, str):
                    return [target, op, n]
                require(
                    op == "==" and n == 1, "expected positive flag for derived input"
                )
                return target
            case _:
                return [translate(child, mapping) for child in node]
    return node


def align(reference, spec, mapping):
    require(mapping.keys() == reference["domain"].keys(), "missing reference fields")
    domain = dict(spec["domain"])
    used = set()
    for key, target in mapping.items():
        lo, hi = reference["domain"][key]
        if isinstance(target, str):
            require(target not in used, "aliased variables")
            used.add(target)
            a, b = domain[target]
            require(
                a <= lo <= hi <= b, f"inferred domain omits reference values: {key}"
            )
            domain[target] = [lo, hi]
        else:
            require([lo, hi] == [0, 1], "derived field must be a flag")
    mapped = {
        key: translate(value, mapping)
        for key, value in reference.items()
        if key != "domain"
    }
    return {**mapped, "domain": domain}, {**spec, "domain": domain}


def benchmark(name):
    doc, delta = load(ROOT / "texts" / f"{name}.txt", ROOT / "runs" / f"{name}.json")
    result = {
        "fields": len(doc["fields"]),
        "references": len(doc["references"]),
        "unresolved": doc["unresolved"],
        "amendment": delta,
    }
    if delta is None:
        result["status"] = "abstained"
        return result
    ref = read(LOCAL if name == "local" else ROOT / "reference" / f"{name}.json")
    mapping = read(ROOT / "alignments.json")[name]
    left, right = align(ref, doc["spec"], mapping)
    check = analyze(left, right)
    result.update(status=check["status"], errors=check["errors"])
    if name == "local":
        residents = {**right["domain"], "is_resident": [1, 1]}
        result["resident_only"] = analyze(
            {**left, "domain": residents}, {**right, "domain": residents}
        )["status"]
    return result


if __name__ == "__main__":
    print(
        json.dumps(
            {p.stem: benchmark(p.stem) for p in sorted((ROOT / "texts").glob("*.txt"))},
            ensure_ascii=False,
            indent=2,
        )
    )
