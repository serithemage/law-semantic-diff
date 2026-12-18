"""Generate a static, allowlisted GitHub Pages artifact from the frozen findings."""

import argparse
import csv
import json
import re
import shutil
from collections import Counter
from html import escape
from pathlib import Path

from lawdiff import compare
from lawdiff.io import read

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LABELS = {"changed": "판정 변화", "review": "검토 필요", "unrelated": "근거 부족"}


def title(row):
    number = row["article"]
    return (
        row["law"]
        + " 제"
        + (number.replace("의", "조의") if "의" in number else number + "조")
    )


def entries(report):
    rows = report["results"]
    for key, r in rows.items():
        if key == report["root"]:
            continue
        witnesses = []
        for k, label in [("gained", "거짓 → 참"), ("lost", "참 → 거짓")]:
            point = r.get("delta", {}).get(k)
            if point:
                witnesses.append(
                    label
                    + " · "
                    + ", ".join(
                        f"{r['fields'][field]} = {v}" for field, v in point.items()
                    )
                )
        yield {
            "article": title(r),
            "status": LABELS[r["status"]],
            "depth": len(r["via"]),
            "path": " → ".join(title(rows[k]) for k in [report["root"], *r["via"]]),
            "reason": r["reason"],
            "review": " · ".join(
                title(rows[k]) for k in r.get("review_dependencies", [])
            ),
            "witness": " / ".join(witnesses),
            "source": "https://www.law.go.kr/lsInfoP.do?lsiSeq=" + r["mst"],
            "context": " ".join(
                dict.fromkeys(
                    c["reason"]
                    for c in r.get("context_checks", [])
                    if c["status"] != r.get("initial_status", r["status"])
                )
            ),
        }


def render(row):
    a = {k: escape(str(v)) for k, v in row.items()}
    notes = ""
    if a["review"]:
        notes += f'<p class="note">중간 조문 검토 필요 · {a["review"]}</p>'
    if a["context"]:
        notes += f'<p class="note">다른 문맥에서의 판정 · {a["context"]}</p>'
    if a["witness"]:
        notes += f'<p class="witness">{a["witness"]}</p>'
    return f'''<details data-state="{a["status"]}" data-depth="{a["depth"]}">
    <summary><span class="state">{a["status"]}</span><strong>{a["article"]}</strong><span class="depth">{a["depth"]}단계</span></summary>
    <div class="body"><p class="path">{a["path"]}</p><p>{a["reason"]}</p>{notes}
    <a href="{a["source"]}">국가법령정보센터에서 해당 법령 보기 ↗</a></div></details>'''


def voting_examples():
    """Evaluate the recorded referendum predicate on each input before publishing."""
    model = json.loads(read(ROOT / "impact/records/001.json")["raw"])
    predicate = model["decisions"]["001723:9"]["predicate"]
    original = model["rules"]
    revised = {**original, "changed": model["replacement"]}
    examples = {}
    for age in (16, 17, 18):
        for citizen in (0, 1):
            # With age fixed, the first predicate is always false. A gain means
            # that the referendum predicate is true at this input.
            fixed = {
                **model["domain"],
                "age": [age, age],
                "citizen": [citizen, citizen],
            }
            examples[f"{age}-{citizen}"] = [
                compare(
                    {
                        "domain": fixed,
                        "rules": rules,
                        "before": ["age", "!=", age],
                        "after": predicate,
                    }
                )["gained"]
                is not None
                for rules in (original, revised)
            ]
    return examples


def insert_prompts(template):
    guide = (ROOT / "docs/clients.md").read_text(encoding="utf-8")
    prompts = re.findall(
        r"<!-- prompt:(\w+) -->\n```text\n(.*?)\n```", guide, re.DOTALL
    )
    if len(prompts) != 5 or {k for k, _ in prompts} != {
        "claude",
        "chatgpt",
        "gemini",
        "file",
        "test",
    }:
        raise ValueError("Missing or duplicate client prompt")
    for key, body in prompts:
        marker = f"<!--PROMPT:{key}-->"
        if template.count(marker) != 1:
            raise ValueError(f"Expected one {marker}")
        template = template.replace(marker, escape(body))
    return template


def build(out, explorer):
    report = json.loads((ROOT / "impact/results.json").read_text())
    items = list(entries(report))
    if Counter(r["status"] for r in items) != {
        "판정 변화": 6,
        "검토 필요": 2,
        "근거 부족": 25,
    } or Counter(r["depth"] for r in items) != {1: 7, 2: 26}:
        raise ValueError("Update the narrative before publishing changed results")
    order = list(LABELS.values())
    items.sort(key=lambda r: order.index(r["status"]))
    template = insert_prompts((HERE / "index.html").read_text())
    if template.count("<!--ROWS-->") != 1:
        raise ValueError("missing results section")
    if template.count("/*VOTES*/null") != 1:
        raise ValueError("missing voting example")
    template = template.replace("/*VOTES*/null", json.dumps(voting_examples()))
    evidence = ["조문 | 판정 | 검토할 중간 조문 | 인용 경로 | 판정 근거"]
    for row in items:
        evidence.append(
            " | ".join(
                [
                    row["article"],
                    row["status"],
                    row["review"],
                    row["path"],
                    row["reason"],
                ]
            )
        )
    template = template.replace("<!--EVIDENCE-->", escape("\n".join(evidence)))
    out.mkdir(exist_ok=False)
    (out / "index.html").write_text(
        template.replace("<!--ROWS-->", "\n".join(map(render, items)))
    )
    shutil.copyfile(explorer, out / "map.html")
    for image in ("share-report.png", "share-map.png"):
        shutil.copyfile(HERE / image, out / image)
    (out / "results.json").write_text(
        json.dumps(items, ensure_ascii=False, indent=2) + "\n"
    )
    with (out / "results.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(items[0]))
        writer.writeheader()
        writer.writerows(items)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--map", type=Path, default=Path("national.html"))
    args = parser.parse_args()
    build(args.output, args.map)
