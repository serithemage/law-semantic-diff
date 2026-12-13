"""Distinguish structural dependencies, Boolean influence and concrete amendments."""

from collections import deque

from .engine import compare_predicates, compile_spec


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
