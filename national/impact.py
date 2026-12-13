"""Replay or assess a single exact-text amendment against the reverse citation graph."""

import argparse
import json
import sqlite3
import subprocess
import tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path

from astra_generate import MODEL
from compound_check import read
from compound_generate import generate
from dual_generate import digest
from lawdiff import unique_keys
from national.query import lookup, trace
from semantic_slice import analyze, paths

PROMPT = Path(__file__).resolve().parents[1] / "impact/prompt.txt"


def article(db, key):
    row = db.execute(
        "SELECT name,mst,effective,article,title,body FROM node JOIN law ON node.law=law.id WHERE node.id=?",
        (key,),
    ).fetchone()
    if not row or not row[-1]:
        raise ValueError(f"missing article body {key}")
    return dict(
        zip(("law", "mst", "effective", "article", "title", "body"), row, strict=True)
    )


def prepare(db, proposal, depth=1, inferred=False):
    root = lookup(db, proposal["law"], proposal["article"])
    current = article(db, root)
    if set(proposal) != {"law", "article", "mst", "original", "replacement"}:
        raise ValueError("unexpected amendment fields")
    if current["mst"] != proposal["mst"]:
        raise ValueError("MST mismatch")
    old, new = proposal["original"], proposal["replacement"]
    if (
        not isinstance(old, str)
        or not old.strip()
        or not isinstance(new, str)
        or old == new
        or current["body"].count(old) != 1
    ):
        raise ValueError(
            "expected a unique, nonempty source and a distinct replacement"
        )
    graph = trace(db, root, True, depth, inferred, limit=1000000)
    if graph["truncated"]:
        raise ValueError("reverse graph truncated")
    routes = {root: []}
    for route in graph["paths"]:
        routes[route[-1]["id"]] = [s["id"] for s in route]
    return {"proposal": proposal, "root": root, "paths": routes}


def payload(db, plan, keys):
    root = plan["root"]
    routes = {root: [], **{k: plan["paths"][k] for k in keys}}
    ids = sorted({root} | {node for route in routes.values() for node in route})
    return {
        **plan,
        "paths": {k: plan["paths"][k] for k in ids},
        "articles": {k: article(db, k) for k in ids},
    }


def infer(data, path, live):
    text = json.dumps(data, ensure_ascii=False, sort_keys=True)
    if not path.exists() and live:
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "input.json"
            source.write_text(text)
            generate(source, path, PROMPT)
    record = read(path)
    if record["model"] != MODEL or record["prompt_sha256"] != digest(
        (PROMPT.read_text() + text).encode()
    ):
        raise ValueError("model, prompt or article content changed")
    return json.loads(record["raw"], object_pairs_hook=unique_keys)


def batches(db, plan):
    # Keep immediate paths in their own batch, stable across depth increases.
    groups = {}
    for key, path in plan["paths"].items():
        if path:
            groups.setdefault(len(path), []).append(key)
    if not groups:
        yield []
    for keys in groups.values():
        batch = []
        for key in keys:
            if batch and (
                len(batch) >= 7
                or len(json.dumps(payload(db, plan, [*batch, key]), ensure_ascii=False))
                > 26000
            ):
                yield batch
                batch = []
            batch.append(key)
        yield batch


def used_fields(node):
    if isinstance(node, dict):
        for child in node.values():
            yield from used_fields(child)
    elif isinstance(node, list):
        match node:
            case [str(name), str(), int()]:
                yield name
            case _:
                for child in node:
                    yield from used_fields(child)


def relevant_fields(target, rules, replacement):
    names = set()
    for version in (rules, {**rules, "changed": replacement}):
        for node in [target, *(version[key] for key in paths(version, target))]:
            names.update(used_fields(node))
    return sorted(names)


def evaluate(data, model):
    if "abstain" in model:
        if not isinstance(model["abstain"], str) or not model["abstain"].strip():
            raise ValueError("empty abstention")
        return {
            k: {"status": "review", "reason": model["abstain"]} for k in data["paths"]
        }
    root = data["root"]
    domain = model["domain"]
    fields = model["fields"]
    rules = model["rules"]
    decisions = model["decisions"]
    if set(domain) != set(fields) or not all(
        isinstance(s, str) and s.strip() for s in fields.values()
    ):
        raise ValueError("invalid field dictionary")
    if (
        set(decisions) != set(data["paths"])
        or decisions[root]["predicate"] != {"ref": "changed"}
        or decisions[root]["status"] != "model"
    ):
        raise ValueError("incomplete decision set or invalid root")
    results = {}
    for key, decision in decisions.items():
        status, quote, reason, target = (
            decision[k] for k in ("status", "quote", "reason", "predicate")
        )
        if (
            not isinstance(quote, str)
            or not quote.strip()
            or quote not in data["articles"][key]["body"]
        ):
            results[key] = {"status": "review", "reason": "원문 인용 불일치"}
            continue
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("missing decision rationale")
        if status in ("review", "unrelated") and target is None:
            results[key] = decision
        elif status == "model" and target is not None:
            analysis = analyze(
                domain, rules, {key: target}, {"changed": model["replacement"]}
            )[key]
            if key != root and "changed" in analysis["unreachable"]:
                raise ValueError(f"{key}: disconnected predicate")
            delta = analysis["amendment"]
            names = relevant_fields(target, rules, model["replacement"])
            for side in ("gained", "lost"):
                if delta[side] is not None:
                    delta[side] = {field: delta[side][field] for field in names}
            results[key] = {
                "fields": {field: fields[field] for field in names},
                "status": "equivalent" if delta["equivalent"] else "changed",
                "quote": quote,
                "reason": reason,
                "delta": delta,
            }
        else:
            raise ValueError(f"{key}: invalid decision status")
    if "delta" not in results[root]:
        raise ValueError("unverified root")
    return results


def run(db, plan, folder, live=False):
    entries = {}
    if live:
        folder.mkdir(parents=True, exist_ok=True)
    for idx, keys in enumerate(batches(db, plan), 1):
        data = payload(db, plan, keys)
        file = folder / f"{idx:03}.json"
        selected = ([plan["root"]] if idx == 1 else []) + keys
        try:
            model = infer(data, file, live)
            evaluated = evaluate(data, model)
        except (
            KeyError,
            ValueError,
            TypeError,
            RuntimeError,
            OSError,
            subprocess.SubprocessError,
            RecursionError,
        ) as exc:
            # Never copy a subprocess's stderr (which may include private input) to the report.
            evaluated = {
                key: {"status": "error", "reason": type(exc).__name__}
                for key in selected
            }
        for key in selected:
            row = data["articles"][key]
            entries[key] = {
                "law": row["law"],
                "article": row["article"],
                "mst": row["mst"],
                "via": plan["paths"][key],
                "batch": file.name,
                **evaluated[key],
            }
        for key in evaluated.keys() - set(selected):
            if key not in entries:
                raise ValueError("missing earlier path")
            entries[key].setdefault("context_checks", []).append(
                {"batch": file.name, **evaluated[key]}
            )
    for entry in entries.values():
        extra = entry.get("context_checks", [])
        if entry["status"] != "error" and any(
            check["status"] != entry["status"] for check in extra
        ):
            entry["initial_status"] = entry["status"]
            entry["status"] = "review"
            entry["warning"] = "입력 문맥에 따라 판정 범위 또는 결론이 다름"
    for entry in entries.values():
        if entry["status"] in ("changed", "equivalent"):
            entry["review_dependencies"] = [
                k
                for k in [plan["root"], *entry["via"][:-1]]
                if entries[k]["status"] in ("review", "error", "unrelated")
            ]
    counts = Counter(v["status"] for k, v in entries.items() if k != plan["root"])
    return {
        "proposal": plan["proposal"],
        "root": plan["root"],
        "candidates": len(entries) - 1,
        "selection": "one shortest article path per candidate",
        "counts": dict(counts),
        "results": entries,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("proposal", type=Path)
    parser.add_argument("--database", type=Path, default=Path("national.sqlite"))
    parser.add_argument("--depth", type=int, choices=range(1, 7), default=1)
    parser.add_argument("--inferred", action="store_true")
    parser.add_argument("--records", type=Path)
    parser.add_argument(
        "--live",
        action="store_true",
        help="Send proposed amendment and cited public articles to GPT-6.3-Astra",
    )
    parser.add_argument("--fail-on", choices=("changed", "review"))
    parser.add_argument("--markdown", action="store_true")
    args = parser.parse_args()
    if not args.records and (args.live or args.fail_on):
        parser.error("--records required for analysis")
    with closing(
        sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        plan = prepare(db, read(args.proposal), args.depth, args.inferred)
        if not args.records:
            print(
                json.dumps(
                    {**plan, "batches": len(list(batches(db, plan)))},
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
        report = run(db, plan, args.records, args.live)
        report.update(depth=args.depth, inferred=args.inferred)
    if args.markdown:
        from national.impact_report import render

        print(render(report))
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    if any(row["status"] == "error" for row in report["results"].values()):
        return 2
    if args.fail_on == "review":
        return int(any(row["status"] == "review" for row in report["results"].values()))
    return int(args.fail_on == "changed" and report["counts"].get("changed", 0) > 0)


if __name__ == "__main__":
    raise SystemExit(main())
