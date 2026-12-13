"""Compare two eligibility predicates on a common integer domain."""

import argparse
import json
import operator
from pathlib import Path

import z3

OPS = {
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    ">=": operator.ge,
    ">": operator.gt,
    "!=": operator.ne,
}


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result


def predicate(rule, variables, resolve):
    match rule:
        case {"ref": str(name)} if len(rule) == 1:
            return resolve(name)
        case {"base": base, "unless": exception, "then": alternate} if len(rule) == 3:
            guard = predicate(exception, variables, resolve)
            return z3.Or(
                z3.And(guard, predicate(alternate, variables, resolve)),
                z3.And(z3.Not(guard), predicate(base, variables, resolve)),
            )
        case [str(name), str(op), value] if (
            name in variables and op in OPS and type(value) is int
        ):
            return OPS[op](variables[name], value)
        case {"not": child} if len(rule) == 1:
            return z3.Not(predicate(child, variables, resolve))
        case dict() if len(rule) == 1:
            key, children = next(iter(rule.items()))
            if key in ("all", "any") and isinstance(children, list) and children:
                combine = z3.And if key == "all" else z3.Or
                return combine(*[predicate(c, variables, resolve) for c in children])
    raise ValueError(f"invalid rule: {rule!r}")


def compile_spec(spec):
    if not isinstance(spec, dict) or set(spec) - {"rules"} != {
        "domain",
        "before",
        "after",
    }:
        raise ValueError("expected domain, before, after")
    domain = spec["domain"]
    if not isinstance(domain, dict) or not domain:
        raise ValueError("expected nonempty domain")
    variables = {}
    bounds = []
    for name, limits in domain.items():
        if not isinstance(name, str) or not name.isidentifier():
            raise ValueError(f"invalid field: {name}")
        match limits:
            case [lo, hi] if type(lo) is int and type(hi) is int and lo <= hi:
                x = variables[name] = z3.Int(name)
                bounds.extend([x >= lo, x <= hi])
            case _:
                raise ValueError(f"invalid bounds: {name}")
    rules = spec.get("rules", {})
    if not isinstance(rules, dict) or not all(
        isinstance(k, str) and k.strip() for k in rules
    ):
        raise ValueError("invalid rules")
    active = set()
    compiled = {}

    def resolve(name):
        if name not in rules:
            raise ValueError(f"undefined reference: {name}")
        if name in active:
            raise ValueError(f"cyclic reference: {name}")
        if name not in compiled:
            active.add(name)
            compiled[name] = predicate(rules[name], variables, resolve)
            active.remove(name)
        return compiled[name]

    for name in rules:
        resolve(name)
    old = predicate(spec["before"], variables, resolve)
    new = predicate(spec["after"], variables, resolve)

    return variables, bounds, old, new


def compare_predicates(variables, bounds, old, new):
    def witness(condition):
        solver = z3.Solver()
        solver.set(timeout=10000)
        solver.add(*bounds, condition)
        status = solver.check()
        if status == z3.unsat:
            return None
        if status != z3.sat:
            raise RuntimeError(solver.reason_unknown())
        model = solver.model()
        return {k: model.eval(v).as_long() for k, v in variables.items()}

    gained = witness(z3.And(new, z3.Not(old)))
    lost = witness(z3.And(old, z3.Not(new)))
    return {
        "equivalent": gained is None and lost is None,
        "gained": gained,
        "lost": lost,
    }


def compare(spec):
    return compare_predicates(*compile_spec(spec))


def verify_versions(reference, candidate):
    """Compile separately so the same rule name may have different meanings."""
    variables, bounds, old, new = compile_spec(reference)
    _, _, proposed_old, proposed_new = compile_spec(candidate)
    if reference["domain"] != candidate["domain"]:
        raise ValueError("domain mismatch")
    return {
        "before": compare_predicates(variables, bounds, old, proposed_old),
        "after": compare_predicates(variables, bounds, new, proposed_new),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--fail-on", choices=["lost", "gained", "change"])
    args = parser.parse_args()
    try:
        spec = json.loads(
            args.spec.read_text(encoding="utf-8"), object_pairs_hook=unique_keys
        )
        result = compare(spec)
    except (ValueError, OSError, RuntimeError, z3.Z3Exception) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.fail_on == "change":
        return int(not result["equivalent"])
    return int(result.get(args.fail_on) is not None)


if __name__ == "__main__":
    raise SystemExit(main())
