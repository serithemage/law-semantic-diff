"""Report article effective dates and upcoming text as collected. Never fill gaps."""

import json
from datetime import datetime

from .impact import article
from .query import lookup

NOT_COLLECTED = "이 판본에는 이 조문의 조문별 시행일을 수집한 기록이 없습니다."
UNMARKED = "법제처 응답이 이 조문을 해당 시행일에 바뀌는 조문으로 표시하지 않았습니다. 이 문구가 시행된 날짜는 수집하지 않았습니다."
MARKED = "법제처 응답이 이 조문을 해당 시행일에 바뀌는 조문으로 표시했습니다. 부칙의 적용례와 경과조치는 반영하지 않았습니다."
UNDATED = "법제처가 시행일을 9999년으로 표시했습니다. 확정된 날짜로 취급하지 않습니다."
NO_UPCOMING = "이 판본에는 시행 예정 조문을 수집한 기록이 없습니다."


def tables(db):
    return {
        r[0] for r in db.execute("select name from sqlite_master where type='table'")
    }


def determinate(day):
    """A real calendar date. The source also sends the year 9999 as a placeholder."""
    try:
        datetime.strptime(day or "", "%Y%m%d")
    except ValueError:
        return False
    return len(day) == 8 and not day.startswith("9999")


def later(day, as_of):
    return day > as_of.replace("-", "") if determinate(day) else None


def dated(effective, changed, as_of):
    """Only a change mark ties the date to this article. Otherwise it stays unknown."""
    if changed == "Y" and determinate(effective):
        return {
            "date": effective,
            "status": "known",
            "future": later(effective, as_of),
            "basis": MARKED,
        }
    basis = UNDATED if (effective or "").startswith("9999") else UNMARKED
    return {"date": None, "status": "unknown", "future": None, "basis": basis}


def article_effective(db, key, as_of):
    row = None
    if "article_date" in tables(db):
        row = db.execute(
            "select effective,changed from article_date where node=?", (key,)
        ).fetchone()
    if not row:
        return {
            "date": None,
            "status": "unknown",
            "future": None,
            "basis": NOT_COLLECTED,
        }
    return dated(*row, as_of)


def resolve(db, law):
    """Find a law ID in the current list or, for laws not yet in force, the upcoming list."""
    name = law.replace(" ", "")
    ids = {
        r[0]
        for r in db.execute(
            "select id from law where id=? or replace(name,' ','')=?", (law, name)
        )
    }
    if "upcoming_law" in tables(db):
        ids.update(
            r[0]
            for r in db.execute(
                "select id from upcoming_law where id=? or replace(name,' ','')=?",
                (law, name),
            )
        )
    if len(ids) != 1:
        raise ValueError("법령명 또는 법령ID를 확인하세요")
    return ids.pop()


def link(mst, effective):
    return f"https://www.law.go.kr/LSW/lsInfoP.do?lsiSeq={mst}&efYd={effective}"


def upcoming(db, lid, as_of, number=None, limit=25, size=600):
    """List upcoming versions of one law and the articles they change."""
    meta = None
    if "upcoming_law" in tables(db):
        meta = db.execute("select value from meta where key='upcoming'").fetchone()
    if not meta:
        return {
            "status": "unknown",
            "basis": NO_UPCOMING,
            "versions": [],
            "articles": [],
            "total": 0,
        }
    versions = [
        {
            "version": key,
            "mst": mst,
            "promulgated": issued or None,
            "effective": effective,
            "amendment": amendment,
            "future": later(effective, as_of),
            "text": status,
            "url": link(mst, effective),
        }
        for key, mst, effective, issued, amendment, status in db.execute(
            "select key,mst,effective,promulgated,amendment,status from upcoming_law where id=? order by effective,mst",
            (lid,),
        )
    ]
    rows = db.execute(
        """select n.version,n.article,n.title,n.body,n.effective,n.changed,l.mst,l.promulgated,l.effective
           from upcoming_node n join upcoming_law l on l.key=n.version
           where n.law=? and (? is null or n.article=?) order by l.effective,l.mst,n.rowid""",
        (lid, number, number),
    ).fetchall()
    held = [v["version"] for v in versions if v["text"] != "collected"]
    return {
        # The list of versions is complete. Text can still be missing for some.
        "status": "partial" if held else "collected",
        "collected_at": json.loads(meta[0])["collected_at"],
        "held_versions": held,
        "versions": versions,
        "articles": [
            {
                "version": key,
                "number": article,
                "title": title,
                "text": body[:size],
                "truncated": len(body) > size,
                "article_effective": dated(effective, changed, as_of),
                "promulgated": issued or None,
                "version_effective": version_day,
                "url": link(mst, version_day),
            }
            for key, article, title, body, effective, changed, mst, issued, version_day in rows[
                :limit
            ]
        ],
        "total": len(rows),
        "note": "시행 예정 판본에서 바뀌는 것으로 표시된 조문만 보관합니다. 현행 본문과 인용 그래프에는 포함하지 않습니다.",
    }


def upcoming_text(db, law, number, version, as_of):
    """Read one stored upcoming article. The version key comes from upcoming()."""
    lid = resolve(db, law)
    number = number.replace("제", "").replace("조", "")
    row = None
    if "upcoming_law" in tables(db):
        row = db.execute(
            """select l.name,l.mst,l.effective,l.promulgated,l.status,n.title,n.body,n.effective,n.changed
               from upcoming_law l left join upcoming_node n on n.version=l.key and n.article=?
               where l.key=? and l.id=?""",
            (number, version, lid),
        ).fetchone()
    if not row:
        raise ValueError(
            "저장된 시행 예정 판본이 아닙니다. upcoming.versions를 확인하세요."
        )
    name, mst, effective, issued, status, title, body, article_day, changed = row
    if status != "collected":
        raise ValueError("이 시행 예정 판본의 본문은 아직 수집하지 못해 보류 중입니다.")
    if body is None:
        raise ValueError(
            "이 시행 예정 판본에서 바뀌는 조문으로 표시되지 않은 조문입니다."
        )
    return {
        "law": name,
        "mst": mst,
        "listing": "시행예정",
        "version": version,
        "promulgated": issued or None,
        "effective": effective,
        "article": number,
        "title": title,
        "body": body,
        "article_effective": dated(article_day, changed, as_of),
        "url": link(mst, effective),
    }


def read_article(db, as_of, law, number, version=""):
    """Current text with its date and upcoming list, or one upcoming text by key."""
    if version:
        return upcoming_text(db, law, number, version, as_of)
    lid = resolve(db, law)
    plain = number.replace("제", "").replace("조", "")
    later = upcoming(db, lid, as_of, plain, limit=10)
    try:
        key = lookup(db, lid, number)
    except ValueError:
        if later["total"]:
            raise ValueError(
                "현행 본문에 없는 조문입니다. 시행 예정 판본에는 있습니다: "
                + ", ".join(a["version"] for a in later["articles"])
                + ". upcoming_version으로 조회하세요."
            ) from None
        raise
    row = article(db, key)
    return row | {
        "listing": "현행",
        "article_effective": article_effective(db, key, as_of),
        "upcoming": later,
        "url": "https://www.law.go.kr/lsInfoP.do?lsiSeq=" + row["mst"],
    }
