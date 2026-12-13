"""Compare two restricted age specifications with Z3 and optionally Catala."""

import argparse
import json
import re
import sys
from pathlib import Path

from experiments.benchmark.cases import inputs
from experiments.catala.check import execute, harness
from experiments.dual.generate import GUIDED, ROOT, SCRIPT, STRUCTURED
from lawdiff import compare, unique_keys
from lawdiff.io import digest

DOMAIN = {"age": [0, 120]}
SIDES = ("before", "after")
LANGS = ("json", "catala")
CATALA = re.compile(
    r"definition\s+prior\s+equals\s+age\s*(>=|>)\s*([0-9]{1,3})\s+"
    r"definition\s+revised\s+equals\s+age\s*(>=|>)\s*([0-9]{1,3})"
)


def parse(language, raw):
    if not isinstance(raw, str):
        raise TypeError("missing output")
    text = raw.strip()
    fenced = re.fullmatch(r"```[a-z_]*\s*\n(.*?)\n```", text, re.DOTALL)
    if fenced:
        text = fenced[1].strip()
    if language == "json":
        obj = json.loads(text, object_pairs_hook=unique_keys)
    elif language == "catala":
        m = CATALA.fullmatch(text)
        if not m:
            raise ValueError("unexpected Catala syntax")
        obj = {"before": ["age", m[1], int(m[2])], "after": ["age", m[3], int(m[4])]}
    else:
        raise ValueError(language)
    if not isinstance(obj, dict) or set(obj) != set(SIDES):
        raise ValueError("expected before and after")
    for rule in obj.values():
        match rule:
            case ["age", ">=" | ">", threshold] if (
                type(threshold) is int and 0 <= threshold <= 120
            ):
                pass
            case _:
                raise ValueError("invalid age rule")
    return obj, text


def differences(left, right):
    result = {}
    for side in SIDES:
        delta = compare({"domain": DOMAIN, "before": left[side], "after": right[side]})
        if not delta["equivalent"]:
            result[side] = {}
            for key, label in [("lost", "left_only"), ("gained", "right_only")]:
                if delta[key] is not None:
                    result[side][label] = delta[key]["age"]
    return result


def native(text, translated):
    # Only the two allowlisted definitions returned by parse() enter the interpreter.
    source = (
        """```catala
declaration scope AgeRule:
  input age content integer
  output prior content boolean
  output revised content boolean
scope AgeRule:
"""
        + text
        + "\n```\n"
    )
    ages = range(121)
    actual = execute(source + harness("AgeRule", [{"age": a} for a in ages]))
    for age in ages:
        for side, field in zip(SIDES, ("prior", "revised"), strict=True):
            _, op, n = translated[side]
            value = age >= n if op == ">=" else age > n
            if actual.get(f"case_{age}_{field}") != str(value).lower():
                raise ValueError(f"Catala translation mismatch at {age}, {side}")


def evaluate(rows, old, new, interpret=False):
    reference = {"before": ["age", ">=", old], "after": ["age", ">=", new]}
    parsed = {}
    report = {}
    for language in LANGS:
        try:
            parsed[language], text = parse(language, rows[language].get("raw"))
        except (TypeError, ValueError) as exc:
            report[language] = {"error": rows[language].get("error", str(exc))}
            continue
        if language == "catala" and interpret:
            native(text, parsed[language])
        report[language] = differences(parsed[language], reference)
    if len(parsed) < 2:
        report["status"] = "invalid"
    else:
        delta = differences(parsed["json"], parsed["catala"])
        if delta:
            report.update(status="disagree", witness=delta)
        elif report["json"]:
            report["status"] = "shared_error"
        else:
            report["status"] = "correct"
    return report


def read_rows(path, script, languages):
    records = {}
    script_hash = digest(script.read_bytes())
    for line in path.read_text().splitlines():
        row = json.loads(line, object_pairs_hook=unique_keys)
        key = row["name"], row["language"]
        if key in records or row["script"] != script_hash:
            raise ValueError(f"duplicate or stale {key}")
        records[key] = row
    rows = {}
    for name, source, _, _ in inputs():
        rows[name] = {}
        for lang in languages:
            row = records.pop((name, lang), None)
            if not row or row["source"] != digest(source.encode()):
                raise ValueError(f"missing or stale response {name}/{lang}")
            rows[name][lang] = row
    if records:
        raise ValueError("unexpected inputs")
    return rows


def replay(directory, interpret=False):
    base = read_rows(directory / "responses.jsonl", SCRIPT, LANGS)
    report = {}
    for mode, script in [
        ("direct", SCRIPT),
        ("guided", GUIDED),
        ("structured", STRUCTURED),
    ]:
        outputs = (
            base
            if mode == "direct"
            else read_rows(directory / f"{mode}.jsonl", script, ["catala"])
        )
        report[mode] = {}
        executed = 0
        for name, _, old, new in inputs():
            rows = {"json": base[name]["json"], "catala": outputs[name]["catala"]}
            result = evaluate(rows, old, new, interpret)
            if "error" not in result["catala"]:
                executed += 1
            report[mode][name] = result
        if interpret:
            print(
                f"{mode}: {executed} Catala programs, {executed * 242} decisions",
                file=sys.stderr,
            )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=ROOT / "dual")
    parser.add_argument("--native", action="store_true")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    report = replay(args.directory, args.native)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if args.check and report != json.loads((ROOT / "dual/report.json").read_text()):
        raise SystemExit("replay differs from recorded findings")
    if args.strict and any(
        r["status"] != "correct" for group in report.values() for r in group.values()
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
