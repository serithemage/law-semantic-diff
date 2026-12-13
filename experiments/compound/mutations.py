"""Toggle each inequality boundary once and validate its distinguishing witness."""

from experiments.compound.check import REFERENCES, ROOT, candidate
from lawdiff import verify_versions

FLIP = {">": ">=", ">=": ">", "<": "<=", "<=": "<"}


def variants(node):
    if isinstance(node, dict):
        for key, child in node.items():
            for updated, field, bound in variants(child):
                yield {**node, key: updated}, field, bound
    elif isinstance(node, list):
        match node:
            case [str(field), str(op), int(bound)] if op in FLIP:
                yield [field, FLIP[op], bound], field, bound
            case _:
                for i, child in enumerate(node):
                    for updated, field, bound in variants(child):
                        yield [*node[:i], updated, *node[i + 1 :]], field, bound


def measure(spec):
    changed = masked = 0
    for altered, field, bound in variants(spec):
        verdict = verify_versions(spec, altered)
        points = [
            r[k]
            for r in verdict.values()
            for k in ("gained", "lost")
            if r[k] is not None
        ]
        if not points:
            masked += 1
            continue
        for p in points:
            if p[field] != bound:
                raise ValueError(f"witness off boundary: {p}")
        changed += 1
    return changed, masked


if __name__ == "__main__":
    for name in REFERENCES:
        spec = candidate(
            ROOT / "inputs" / f"{name}.json", ROOT / "runs" / f"{name}.json"
        )
        changed, masked = measure(spec)
        print(f"{name}: {changed} changed, {masked} equivalent")
