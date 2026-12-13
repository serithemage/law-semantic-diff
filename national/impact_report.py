"""Human-readable view of the candidate report."""

import html

LABELS = {
    "changed": "판정 변화",
    "equivalent": "명세상 동등",
    "review": "검토 필요",
    "unrelated": "관련 근거 부족",
    "error": "처리 오류",
}


def clean(s):
    return html.escape(s).replace("|", "&#124;").replace("\n", " ")


def label(row):
    return (
        clean(row["law"])
        + " 제"
        + row["article"].replace("의", "조의")
        + ("" if "의" in row["article"] else "조")
    )


def render(report):
    proposal = report["proposal"]
    rows = report["results"]
    root = rows[report["root"]]
    lines = [
        "# " + label(root) + " 가상 개정 영향 분석",
        "",
        "> 종전  " + clean(proposal["original"]),
        ">",
        "> 가정  " + clean(proposal["replacement"]),
        "",
        f"개정 조문을 제외한 후보 {report['candidates']}건. "
        + " · ".join(f"{LABELS[k]} {report['counts'].get(k, 0)}건" for k in LABELS),
        "",
        "‘판정 변화’는 모델이 작성한 조건식에 대해 Z3가 반례를 찾았다는 뜻이다. 관련 근거 부족은 모델의 경로별 분류다. 실제 법적 효과를 확정하지 않는다.",
        "",
    ]
    for key, row in sorted(
        rows.items(),
        key=lambda pair: (
            -1 if pair[0] == report["root"] else list(LABELS).index(pair[1]["status"])
        ),
    ):
        name = label(row)
        lines.extend(
            [
                f"## {name} · {LABELS[row['status']]}",
                "",
                " → ".join(label(rows[k]) for k in [report["root"], *row["via"]]),
                "",
                clean(row["reason"]),
                "",
            ]
        )
        if "warning" in row:
            lines.extend(["**" + row["warning"] + "**", ""])
            for check in row["context_checks"]:
                lines.extend(
                    [
                        f"- {check['batch']} · {LABELS[check['status']]} · {clean(check['reason'])}",
                        "",
                    ]
                )
        if row.get("review_dependencies"):
            lines.extend(
                [
                    "**중간 조문 검토 필요**  "
                    + ", ".join(label(rows[k]) for k in row["review_dependencies"]),
                    "",
                ]
            )
        for direction, title in [("gained", "거짓 → 참"), ("lost", "참 → 거짓")]:
            point = row.get("delta", {}).get(direction)
            if point:
                lines.extend(
                    [
                        f"- {title}  "
                        + ", ".join(
                            f"{clean(row['fields'][k])} = {v}" for k, v in point.items()
                        ),
                        "",
                    ]
                )
        lines.extend(
            [
                f"[국가법령정보센터](https://www.law.go.kr/lsInfoP.do?lsiSeq={row['mst']}) · [모델 기록](records/{row['batch']})",
                "",
            ]
        )
    return "\n".join(lines).strip()
