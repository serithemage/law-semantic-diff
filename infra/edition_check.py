"""Regression checks using two archived editions and the published 2019 excerpt."""

from pathlib import Path

from national.changes import archived, differences

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "national.sqlite"
START = "2026-12-13"
END = "2026-12-18"


def main():
    def check(law, number):
        return archived(DB, law, START, END, number=number)

    electricity = check("전기사업법", "20")
    assert electricity["before"]["law"]["effective"] == "20260918"
    assert electricity["after"]["law"]["effective"] == "20261216"
    assert electricity["after"]["law"]["promulgated"] == "20260915"
    assert electricity["counts"] == {"edited": 1, "link_added": 3}

    airport = check("공항시설법", "62의2")
    assert airport["counts"]["deleted"] == 1
    assert airport["counts"]["link_removed"] > 0
    plant = check("식물방역법 시행규칙", "23")
    assert plant["counts"]["link_reclassified"] == 1
    assert "link_removed" not in plant["counts"]
    fund = check("015276", "1")
    assert fund["before"]["law"] is None and fund["counts"]["added"] == 1

    # Compare just these excerpts. A shared title cannot prove a renumbering.
    title = "시ㆍ읍의 설치기준 등"
    text = (ROOT / "experiments/references/context.txt").read_text()
    old = text.split(f"지방자치법 제7조({title}) ")[1].split("\n\n")[0]
    import sqlite3
    from contextlib import closing

    with closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as db:
        new = db.execute("select title,body from node where id='001656:10'").fetchone()
    assert ("review", "7", None, ["10"]) in list(
        differences({"7": (title, old)}, {"10": new})
    )
    print("OK historical editions, citations, dates, movement review")


if __name__ == "__main__":
    main()
