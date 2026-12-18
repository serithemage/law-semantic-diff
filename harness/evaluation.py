"""Score impact candidates against expectations recorded before any system output."""

import argparse
import json
import os
import re
import sqlite3
from collections import Counter
from contextlib import ExitStack, closing
from copy import deepcopy
from datetime import UTC, date, datetime
from pathlib import Path

from lawdiff import compare as compare_spec
from lawdiff import compile_spec
from lawdiff.io import read
from national.changes import compare, law_id, paths, source
from national.edition import catalog, materialize, storage
from national.portable import checksum
from national.refresh import load_inventory

from .intake import HERE, approved_cases, fingerprint, require

CASES = HERE / "cases"
SPLITS = ("development", "evaluation")
DOMAINS = ("선거", "복지")
REQUIRED = 10
CASE = {
    "id",
    "split",
    "hypothetical",
    "domain",
    "amendment",
    "trace",
    "expectations",
    "context",
}
AMENDMENT = {
    "law",
    "articles",
    "before",
    "after",
    "promulgated",
    "effective",
    "sources",
}
REVIEW = {"reviewer", "scope", "affected", "held", "decisions", "recorded_at", "sha256"}
CONTEXT = {"exceptions", "transitional", "assumptions"}
CAUSES = {
    "missed": {"detection", "expectation"},
    "wrong_link": {"detection", "expectation"},
    "decision": {"spec", "verifier", "expectation"},
}
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
NODE = re.compile(r"[0-9A-Za-z]{6}:\d+(?:의\d+)*")
NUMBER = re.compile(r"\d+(?:의\d+)*")
REVIEWER = re.compile(r"[A-Za-z0-9-]+")


def strings(value, pattern=None):
    require(
        isinstance(value, list)
        and all(isinstance(x, str) and x.strip() for x in value)
        and len(set(value)) == len(value),
        "expected a list of distinct strings",
    )
    require(
        pattern is None or all(pattern.fullmatch(x) for x in value),
        "malformed article or law identifier",
    )
    return value


def day(value):
    require(isinstance(value, str), "expected an ISO date")
    return date.fromisoformat(value)


def moment(value):
    require(isinstance(value, str), "expected an ISO timestamp")
    result = datetime.fromisoformat(value)
    require(result.tzinfo is not None, "timestamp needs a time zone")
    return result


def seal(case, expectation):
    """Bind one reviewer's expectation to the amendment it was written for."""
    body = {k: v for k, v in expectation.items() if k != "sha256"}
    return fingerprint(
        {k: case[k] for k in ("id", "amendment", "trace")} | {"expectation": body}
    )


def pin(case):
    """The condition spec is system output, so it is hashed with the results."""
    return fingerprint({k: v for k, v in case.items() if k != "spec"})


def validate(case):
    require(
        isinstance(case, dict) and set(case) - {"spec"} == CASE,
        "unexpected case fields",
    )
    require(isinstance(case["id"], str) and ID.fullmatch(case["id"]), "invalid case id")
    require(
        case["split"] in SPLITS and case["domain"] in DOMAINS,
        "unknown split or domain",
    )
    require(type(case["hypothetical"]) is bool, "label the case hypothetical or real")
    a = case["amendment"]
    require(
        isinstance(a, dict)
        and set(a) == AMENDMENT
        and isinstance(a["law"], str)
        and a["law"].strip(),
        "unexpected amendment fields",
    )
    require(strings(a["articles"], NUMBER), "name the amended articles")
    require(day(a["before"]) < day(a["after"]), "edition dates must ascend")
    day(a["promulgated"])
    day(a["effective"])
    require(
        all(x.startswith("https://") for x in strings(a["sources"])),
        "sources must be https links",
    )
    require(
        case["hypothetical"] or a["sources"],
        "a real amendment needs an official source link",
    )
    trace = case["trace"]
    require(
        isinstance(trace, dict)
        and set(trace) == {"depth", "inferred"}
        and type(trace["depth"]) is int
        and trace["depth"] in (1, 2)
        and type(trace["inferred"]) is bool,
        "trace needs depth 1-2 and inferred",
    )
    context = case["context"]
    require(isinstance(context, dict) and set(context) == CONTEXT, "unexpected context")
    for notes in context.values():
        strings(notes)
    domain = None
    if "spec" in case:
        compile_spec(case["spec"])
        domain = case["spec"]["domain"]
    reviews = case["expectations"]
    require(isinstance(reviews, list) and reviews, "at least one expectation")
    for e in reviews:
        require(
            isinstance(e, dict) and set(e) == REVIEW, "unexpected expectation fields"
        )
        require(
            isinstance(e["reviewer"], str) and REVIEWER.fullmatch(e["reviewer"]),
            "invalid reviewer",
        )
        scope = set(strings(e["scope"], NODE))
        affected = set(strings(e["affected"], NODE))
        held = set(strings(e["held"], NODE))
        require(
            scope and affected | held <= scope and not affected & held,
            "affected and held articles must be distinct and inside a nonempty scope",
        )
        require(isinstance(e["decisions"], list), "decisions must be a list")
        for d in e["decisions"]:
            require(
                isinstance(d, dict)
                and set(d) == {"input", "before", "after"}
                and all(type(d[s]) is bool for s in ("before", "after"))
                and isinstance(d["input"], dict)
                and d["input"]
                and all(type(v) is int for v in d["input"].values()),
                "invalid expected decision",
            )
            require(
                domain is None
                or d["input"].keys() == domain.keys()
                and all(lo <= d["input"][k] <= hi for k, (lo, hi) in domain.items()),
                "decision input outside the spec domain",
            )
        moment(e["recorded_at"])
        require(
            e["sha256"] == seal(case, e), "expectation changed after it was recorded"
        )
    require(
        len({e["reviewer"].lower() for e in reviews}) == len(reviews),
        "one expectation per reviewer",
    )
    return case


def distinct(cases):
    seen = set()
    for case in cases.values():
        a = case["amendment"]
        keys = {(a["law"].replace(" ", ""), a["effective"], n) for n in a["articles"]}
        require(not keys & seen, "the same amendment appears in two cases or splits")
        seen |= keys


def load(folder=None):
    folder = folder or CASES
    cases = {}
    for split in SPLITS:
        for path in sorted((folder / split).glob("*.json")):
            case = validate(read(path))
            require(
                case["split"] == split and path.stem == case["id"],
                "case file must match its id and split",
            )
            require(case["id"] not in cases, "case cannot be in both splits")
            cases[case["id"]] = case
    distinct(cases)
    return cases


def register(draft, folder=None, now=None):
    """Timestamp and hash new expectations. Refuse once system output exists."""
    folder = folder or CASES
    case = deepcopy(draft)
    require(
        isinstance(case, dict)
        and isinstance(case.get("id"), str)
        and ID.fullmatch(case["id"])
        and case.get("split") in SPLITS
        and isinstance(case.get("expectations"), list),
        "invalid case draft",
    )
    require(
        not (folder / "results" / f"{case['id']}.json").exists(),
        "results exist: expectations can no longer be recorded",
    )
    cases = load(folder)
    known = cases.get(case["id"])
    old = known["expectations"] if known else []

    def rest(doc):
        return {k: v for k, v in doc.items() if k not in ("expectations", "spec")}

    require(
        known is None
        or rest(known) == rest(case)
        and case["expectations"][: len(old)] == old,
        "a registered case only accepts additional expectations",
    )
    fresh = case["expectations"][len(old) :]
    require(fresh, "no new expectation to record")
    stamp = (now or datetime.now(UTC)).isoformat(timespec="seconds")
    for e in fresh:
        require(
            isinstance(e, dict) and not e.keys() & {"recorded_at", "sha256"},
            "the tool stamps new expectations",
        )
        e["recorded_at"] = stamp
        e["sha256"] = seal(case, e)
    distinct(cases | {case["id"]: validate(case)})
    return write(folder / case["split"] / f"{case['id']}.json", case, bool(known))


def write(path, doc, replace=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w" if replace else "x", encoding="utf-8") as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
        f.write("\n")
    return path


def decide(spec, point):
    from .checks import compile_at

    return compile_at(spec)(point)


def formal(case):
    """Compare the condition spec with Z3. Without a usable formula, hold."""
    points = {
        fingerprint(d["input"]): d["input"]
        for e in case["expectations"]
        for d in e["decisions"]
    }
    spec = case.get("spec")
    if spec is None:
        return {"status": "hold", "reason": "no condition spec"} if points else None
    try:
        delta = compare_spec(spec)
    except RuntimeError as exc:
        return {"status": "hold", "reason": f"solver: {exc}"}
    return {
        "status": "compared",
        "spec_sha256": fingerprint(spec),
        **delta,
        "decisions": [
            {"input": point, "actual": decide(spec, point)} for point in points.values()
        ],
    }


def detect(case, dbs, editions=None, inventories=({}, {})):
    """List articles whose citation path reaches an amended article in either edition."""
    a, trace = case["amendment"], case["trace"]
    editions = editions or [{"as_of": a["before"]}, {"as_of": a["after"]}]
    lid = law_id(dbs, a["law"])
    roots = [f"{lid}:{n}" for n in a["articles"]]
    reached, diff = {}, {}
    for n in a["articles"]:
        report = compare(
            dbs,
            editions,
            inventories,
            lid,
            number=n,
            depth=trace["depth"],
            reverse=True,
            inferred=trace["inferred"],
            limit=1,
        )
        diff[n] = {
            "counts": report["counts"],
            "date_changes": report["date_changes"],
            "law": [report["before"]["law"], report["after"]["law"]],
        }
        for i, db in enumerate(dbs):
            graph = paths(db, lid, n, trace["depth"], True, trace["inferred"])
            for path in graph:
                node = path[-1][0]
                if node in roots:
                    continue
                explicit = all(
                    any(level == "명시" for _, level in graph[path[:j]])
                    for j in range(1, len(path) + 1)
                )
                item = reached.setdefault(node, {"editions": [], "rank": None})
                side = ("before", "after")[i]
                if side not in item["editions"]:
                    item["editions"].append(side)
                rank = (not explicit, len(path))
                if item["rank"] is None or rank < item["rank"]:
                    origin = source(
                        db, node.split(":")[0], editions[i]["as_of"], inventories[i]
                    )
                    item.update(
                        rank=rank, path=[list(edge) for edge in path], source=origin
                    )
    candidates = {}
    for node, item in sorted(reached.items()):
        hold, _ = item.pop("rank")
        candidates[node] = {"status": "hold" if hold else "candidate", **item}
    return {
        "editions": editions,
        "roots": roots,
        "trace": trace,
        "diff": diff,
        "candidates": candidates,
        "condition": formal(case),
    }


def attach(case, output, folder=None, now=None):
    """Store the first system output next to the hash of the case it answers."""
    validate(case)
    stamp = (now or datetime.now(UTC)).replace(microsecond=0)
    require(
        all(moment(e["recorded_at"]) < stamp for e in case["expectations"]),
        "expectations must precede the results",
    )
    doc = {
        "id": case["id"],
        "case_sha256": pin(case),
        "attached_at": stamp.isoformat(),
        "output": output,
    }
    doc["sha256"] = fingerprint(doc)
    return write((folder or CASES) / "results" / f"{case['id']}.json", doc)


def verify(case, result):
    """Refuse to score when the case or its results changed after they were joined."""
    require(
        isinstance(result, dict)
        and set(result) == {"id", "case_sha256", "attached_at", "output", "sha256"}
        and result["id"] == case["id"],
        "unexpected results document",
    )
    body = {k: v for k, v in result.items() if k != "sha256"}
    require(fingerprint(body) == result["sha256"], "results changed after scoring")
    require(
        result["case_sha256"] == pin(case),
        "case or expectation changed after results were attached",
    )
    attached = moment(result["attached_at"])
    require(
        all(moment(e["recorded_at"]) < attached for e in case["expectations"]),
        "expectation was recorded after the results",
    )
    return result["output"]


def record(case_id, folder=None):
    folder = folder or CASES
    cases = load(folder)
    require(case_id in cases, "unknown amendment case")
    path = folder / "results" / f"{case_id}.json"
    require(path.is_file(), "the case has no attached results")
    return cases[case_id], read(path)


def judge(case, output):
    """Tally one case inside the scope the reviewers recorded."""
    reviews = case["expectations"]
    scopes = [set(e["scope"]) - set(output["roots"]) for e in reviews]
    common, union = set.intersection(*scopes), set.union(*scopes)
    agreed, disputed = {}, []
    for node in sorted(common):
        seen = {
            "affected"
            if node in e["affected"]
            else "held"
            if node in e["held"]
            else "unaffected"
            for e in reviews
        }
        if len(seen) == 1:
            agreed[node] = seen.pop()
        else:
            disputed.append(node)
    found = {
        status: {n for n, c in output["candidates"].items() if c["status"] == status}
        for status in ("candidate", "hold")
    }
    hits = found["candidate"]
    affected = {n for n, label in agreed.items() if label == "affected"}
    clear = {n for n, label in agreed.items() if label == "unaffected"}
    findings = [{"finding": "missed", "article": n} for n in sorted(affected - hits)]
    findings += [{"finding": "wrong_link", "article": n} for n in sorted(hits & clear)]
    tally = Counter(
        tp=len(hits & affected),
        fp=len(hits & clear),
        fn=len(affected - hits),
        articles=len(affected | clear),
        reached=len((hits | found["hold"]) & union),
        held=len(found["hold"] & union),
        reviewer_held=len(agreed) - len(affected | clear),
    )
    if len(reviews) > 1:
        tally.update(
            compared=len(union),
            disputed=len(disputed),
            scope_only=len(union - common),
        )
    condition = output["condition"]
    if condition:
        tally["asked"] += 1
    if condition and condition["status"] == "hold":
        tally["condition_held"] += 1
    elif condition:
        actual = {fingerprint(d["input"]): d["actual"] for d in condition["decisions"]}
        expected = {}
        for e in reviews:
            for d in e["decisions"]:
                key = fingerprint(d["input"])
                expected.setdefault(key, (d["input"], set()))[1].add(
                    (d["before"], d["after"])
                )
        wrong = 0
        for key, (point, answers) in expected.items():
            if len(answers) > 1:
                tally["disputed_decisions"] += 1
                continue
            tally["points"] += 1
            want = list(answers.pop())
            if actual[key] != want:
                wrong += 1
                findings.append(
                    {
                        "finding": "decision",
                        "input": point,
                        "expected": want,
                        "actual": actual[key],
                    }
                )
        tally.update(
            wrong_points=wrong,
            formulas=int(bool(tally["points"])),
            wrong_formulas=int(bool(wrong)),
        )
    return {
        "tally": tally,
        "findings": findings,
        "disputed": disputed,
        "outside_scope": sorted((hits | found["hold"]) - union),
        "held": sorted(found["hold"] & union),
    }


def ratio(numerator, denominator):
    """An empty denominator means not computable. It is never reported as 0 or 1."""
    return {
        "value": round(numerator / denominator, 4) if denominator else None,
        "numerator": numerator,
        "denominator": denominator,
        "computable": bool(denominator),
    }


def metrics(t):
    return {
        "precision": ratio(t["tp"], t["tp"] + t["fp"]),
        "recall": ratio(t["tp"], t["tp"] + t["fn"]),
        "condition_error_rate": ratio(t["wrong_formulas"], t["formulas"]),
        "decision_error_rate": ratio(t["wrong_points"], t["points"]),
        "candidate_hold_rate": ratio(t["held"], t["reached"]),
        "condition_hold_rate": ratio(t["condition_held"], t["asked"]),
        "reviewer_disagreement": ratio(t["disputed"] + t["scope_only"], t["compared"]),
    }


def target(test):
    return test["id"], test.get("article") or fingerprint(test["input"])


def notes(case, output):
    """Flag where the stored editions do not show the amendment as recorded."""
    effective = case["amendment"]["effective"].replace("-", "")
    for n, item in output["diff"].items():
        kinds = item["counts"].keys() - {
            "link_added",
            "link_removed",
            "link_reclassified",
        }
        if not kinds:
            yield f"no_text_change:{n}"
        if "review" in kinds:
            yield f"ambiguous_move:{n}"
        law = item["law"][1]
        if law and law["effective"].replace("-", "") != effective:
            yield f"effective_date_differs:{n}"


def score(split="evaluation", folder=None, approved=None):
    require(split in SPLITS, "unknown split")
    folder = folder or CASES
    causes = {
        target(test): test["cause"]
        for _, test in approved_cases(approved or HERE / "approved")
        if test["case"] == "amendment"
    }
    total = Counter()
    domains = {d: Counter() for d in DOMAINS}
    real = Counter()
    rows, pending, classified = [], [], Counter()
    for case_id, case in load(folder).items():
        if case["split"] != split:
            continue
        path = folder / "results" / f"{case_id}.json"
        if not path.is_file():
            pending.append(case_id)
            continue
        result = read(path)
        output = verify(case, result)
        verdict = judge(case, output)
        tally = verdict.pop("tally")
        total.update(tally)
        domains[case["domain"]].update(tally)
        real[case["domain"]] += not case["hypothetical"]
        for finding in verdict["findings"]:
            finding["cause"] = causes.get(target({"id": case_id, **finding}))
            classified[finding["cause"] or "unreviewed"] += 1
        condition = output["condition"] or {"status": "not requested"}
        rows.append(
            {
                "id": case_id,
                "domain": case["domain"],
                "hypothetical": case["hypothetical"],
                "amendment": case["amendment"],
                "editions": output["editions"],
                "reviewers": [
                    {k: e[k] for k in ("reviewer", "recorded_at", "sha256")}
                    for e in case["expectations"]
                ],
                "attached_at": result["attached_at"],
                "counts": dict(tally),
                **verdict,
                "differing_inputs": {
                    k: condition[k]
                    for k in ("status", "reason", "equivalent", "gained", "lost")
                    if k in condition
                },
                **case["context"],
                "notes": list(notes(case, output)),
            }
        )
    return {
        "split": split,
        "sample": {
            "cases": len(rows),
            "pending": pending,
            "hypothetical": sum(row["hypothetical"] for row in rows),
            "real_by_domain": {d: real[d] for d in DOMAINS},
            "articles": total["articles"],
            "decision_points": total["points"],
        },
        "completion": {
            "required_real_cases_per_domain": REQUIRED,
            "met": split == "evaluation"
            and all(real[d] >= REQUIRED for d in DOMAINS)
            and not pending,
        },
        "metrics": metrics(total),
        "by_domain": {d: metrics(t) for d, t in domains.items()},
        "classification": dict(classified),
        "cases": rows,
        "note": "전문가가 기록한 범위 안에서만 계산한다. 분모가 0인 지표는 value가 null이다. 가상 사례는 완료 기준에 세지 않는다.",
    }


def findings_of(case_id):
    case, result = record(case_id)
    return case, result, judge(case, verify(case, result))["findings"]


def counterexample(finding, case_id, cause):
    """Turn one finding and its reviewed cause into a regression test."""
    kind = finding["finding"]
    require(cause in CAUSES[kind], "cause does not fit the finding")
    base = {"case": "amendment", "id": case_id, "cause": cause}
    if kind == "decision":
        before, after = finding["actual" if cause == "expectation" else "expected"]
        return base | {"input": finding["input"], "before": before, "after": after}
    present = (kind == "missed") != (cause == "expectation")
    return base | {
        "article": finding["article"],
        "expected": "candidate" if present else "excluded",
    }


def evidence(test):
    """Accept only a test that restates a finding of the pinned results."""
    require(
        isinstance(test.get("id"), str)
        and ID.fullmatch(test["id"])
        and isinstance(test.get("cause"), str),
        "invalid amendment case",
    )
    case, result, findings = findings_of(test["id"])
    require(
        any(
            test["cause"] in CAUSES[f["finding"]]
            and counterexample(f, test["id"], test["cause"]) == test
            for f in findings
        ),
        "not a recorded counterexample",
    )
    return fingerprint([pin(case), result["sha256"]])


def regress(test, outputs=None):
    """Return the expected value, the actual value and whether it is current output."""
    case, result = record(test["id"])
    if "article" in test:
        fresh = test["id"] in (outputs or {})
        output = outputs[test["id"]] if fresh else verify(case, result)
        status = output["candidates"].get(test["article"], {}).get("status")
        actual = "candidate" if status == "candidate" else "excluded"
        return test["expected"], actual, fresh
    spec = case.get("spec")
    actual = decide(spec, test["input"]) if spec else None
    return [test["before"], test["after"]], actual, True


def audit(folder=None):
    folder = folder or CASES
    cases = load(folder)
    stored = {path.stem: path for path in (folder / "results").glob("*.json")}
    require(stored.keys() <= cases.keys(), "results without a case")
    for case_id, path in stored.items():
        verify(cases[case_id], read(path))
    return {
        **Counter(case["split"] for case in cases.values()),
        "with_results": len(stored),
    }


def open_editions(case, database=None, files=None):
    a = case["amendment"]
    if files:
        chosen = [
            {"as_of": a[side], "version": checksum(path)}
            for side, path in zip(("before", "after"), files, strict=True)
        ]
        return files, chosen, ({}, {})
    versions = catalog()
    require(
        a["before"] in versions and a["after"] in versions,
        "no archived edition for the case dates",
    )
    chosen = [versions[a["before"]], versions[a["after"]]]
    inventories = [
        load_inventory(storage(), os.environ["LAW_EDITION_BUCKET"], item)
        for item in chosen
    ]
    editions = [{k: item[k] for k in ("as_of", "version")} for item in chosen]
    return materialize(database, chosen), editions, inventories


def execute(case, database=None, files=None):
    files, editions, inventories = open_editions(case, database, files)
    with ExitStack() as stack:
        dbs = [
            stack.enter_context(
                closing(sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True))
            )
            for p in files
        ]
        return detect(case, dbs, editions, inventories)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("register").add_argument("draft", type=Path)
    for name in ("run", "replay"):
        sub = commands.add_parser(name)
        sub.add_argument("id")
        sub.add_argument("--archive", type=Path, default=Path("national.sqlite"))
        sub.add_argument("--before-db", type=Path)
        sub.add_argument("--after-db", type=Path)
    commands.add_parser("score").add_argument(
        "--split", choices=SPLITS, default="evaluation"
    )
    promote = commands.add_parser("counterexample")
    promote.add_argument("id")
    promote.add_argument("--cause", required=True)
    which = promote.add_mutually_exclusive_group(required=True)
    which.add_argument("--article")
    which.add_argument("--input", type=json.loads)
    args = parser.parse_args()
    try:
        if args.command == "register":
            path = register(read(args.draft))
            result = {
                "file": str(path),
                "publish_before_run": [e["sha256"] for e in read(path)["expectations"]],
            }
        elif args.command in ("run", "replay"):
            cases = load()
            require(args.id in cases, "unknown amendment case")
            require(
                bool(args.before_db) == bool(args.after_db),
                "give both edition databases or neither",
            )
            files = [args.before_db, args.after_db] if args.before_db else None
            output = execute(cases[args.id], args.archive, files)
            if args.command == "run":
                result = {"file": str(attach(cases[args.id], output))}
            else:
                result = {args.id: output}
        elif args.command == "score":
            result = score(args.split)
        else:
            _, _, findings = findings_of(args.id)
            key = target({"id": args.id, "article": args.article, "input": args.input})
            match = [f for f in findings if target({"id": args.id, **f}) == key]
            require(match, "no such finding in the pinned results")
            result = counterexample(match[0], args.id, args.cause)
    except ValueError as exc:
        print(f"error: {exc}")
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
