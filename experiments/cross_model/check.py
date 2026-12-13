"""Compare Astra JSON with saved Apple Catala and verify age phrases independently."""

import argparse
import json
import re
from pathlib import Path

from experiments.benchmark.cases import inputs
from experiments.cross_model import generate as astra_generate
from experiments.dual.check import DOMAIN, differences, evaluate, parse, read_rows
from experiments.dual.generate import ROOT, STRUCTURED, infer
from lawdiff import compare

DIR = ROOT / "cross_model"
AGE = re.compile(r"(?<![0-9])([0-9]{1,3})세\s*(이상|초과|부터)?")
LABEL = {">=": "이상", ">": "초과"}


def render(spec):
    def clause(side):
        _, op, age = spec[side]
        return f"{age}세 {LABEL[op]}"

    return f"개정 전 {clause('before')}. 개정 후 {clause('after')}."


def extract(text):
    """Recognize only ordered, two-bound Korean amendment patterns."""
    matches = list(AGE.finditer(text))
    if len(matches) != 2 or re.search(
        "이하|미만|제외|다만|예외|아니|않|이내|한하|불가|금지", text
    ):
        return None
    first, second = matches
    prefix = text[: first.start()]
    middle = text[first.end() : second.start()]
    tail = text[second.end() :]
    paired = "개정 전" in prefix and "개정 후" in middle
    changed = (
        re.fullmatch(r'["”]?를\s*["“]?', middle)
        or re.fullmatch(r"에서\s*(?:남녀 모두\s*)?(?:만\s*)?", middle)
        or re.fullmatch(r"인 정당 가입 연령을\s*", middle)
        or ("본래" in prefix and "개정으로" in middle)
    )
    if not paired and not (changed and re.match(r'\s*["”]?(?:으로|로|가 됨)', tail)):
        return None
    result = {}
    for side, m in zip(("before", "after"), matches, strict=True):
        age = int(m[1])
        if age > 120:
            return None
        op = None
        if m[2] or text[: m.start()].rstrip().endswith("최소 나이는"):
            op = ">" if m[2] == "초과" else ">="
        result[side] = ["age", op, age]
    return result


def reverse(source, spec):
    sentence = render(spec)
    recovered = extract(sentence)
    if recovered != spec:
        raise ValueError("rendering changed the predicate")
    evidence = extract(source)
    status = "match"
    incomplete = []
    conflicts = []
    if evidence is None:
        status = "review"
    else:
        for side, rule in evidence.items():
            if rule[1] is None:
                incomplete.append(side)
                if rule[2] != recovered[side][2]:
                    conflicts.append(side)
            elif not compare(
                {"domain": DOMAIN, "before": rule, "after": recovered[side]}
            )["equivalent"]:
                conflicts.append(side)
        if conflicts:
            status = "conflict"
        elif incomplete:
            status = "review"
    return {
        "korean": sentence,
        "source_check": status,
        "conflicts": conflicts,
        "missing_operator": incomplete,
    }


def audit(source, rows):
    checks = {}
    for lang, row in rows.items():
        try:
            spec, _ = parse(lang, row.get("raw"))
        except (TypeError, ValueError):
            checks[lang] = {"source_check": "invalid"}
        else:
            checks[lang] = reverse(source, spec)
    return checks


def live(source):
    if not source.strip():
        raise ValueError("empty source")
    rows = {
        "json": {"raw": astra_generate.infer(source)},
        "catala": infer("live", source, "catala", STRUCTURED),
    }
    checks = audit(source, rows)
    report = {"source": source, "rows": rows, "reverse": checks}
    statuses = {item["source_check"] for item in checks.values()}
    if "invalid" in statuses:
        return report, 2
    left, _ = parse("json", rows["json"]["raw"])
    right, _ = parse("catala", rows["catala"]["raw"])
    report["witness"] = differences(left, right)
    if report["witness"] or "conflict" in statuses:
        return report, 1
    return report, 3 if "review" in statuses else 0


def replay(path):
    script = (
        DIR / "original.py.txt"
        if path.read_bytes() == (DIR / "astra.jsonl").read_bytes()
        else Path(astra_generate.__file__)
    )
    astra = read_rows(path, script, ["json"])
    apple = read_rows(ROOT / "dual/structured.jsonl", STRUCTURED, ["catala"])
    report = {}
    for name, source, old, new in inputs():
        if astra[name]["json"]["model"] != astra_generate.MODEL:
            raise ValueError("unexpected model")
        rows = {**astra[name], **apple[name]}
        report[name] = {
            "source": source,
            "reverse": audit(source, rows),
            "reference": evaluate(rows, old, new),
        }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("responses", nargs="?", type=Path, default=DIR / "astra.jsonl")
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--live",
        type=Path,
        help="Send a single text file to GPT-6.3-Astra and local Apple Foundation Models",
    )
    args = parser.parse_args()
    if args.live:
        if args.check:
            parser.error("choose --live or --check")
        report, code = live(args.live.read_text(encoding="utf-8"))
        print(json.dumps(report, ensure_ascii=False, indent=2))
        raise SystemExit(code)
    report = replay(args.responses)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.check and report != json.loads((DIR / "report.json").read_text()):
        raise SystemExit("review changes to the cross-model baseline")
