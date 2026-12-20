"""Compare archived statutes and their citation paths, without inferring legal effect."""

import argparse
import json
import os
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
from datetime import date
from pathlib import Path

from .edition import catalog, materialize, storage
from .effective import article_effective, upcoming
from .refresh import load_inventory


class Absent(ValueError):
    """The article is in neither edition. Callers that reported its removal
    earlier can tell this apart from a mistyped number."""

    def __init__(self, message, law):
        super().__init__(message)
        self.law = law


def law_id(dbs, law):
    ids = {
        row[0]
        for db in dbs
        for row in db.execute(
            "select id from law where id=? or replace(name,' ','')=?",
            (law, law.replace(" ", "")),
        )
    }
    if len(ids) != 1:
        raise ValueError("두 판본에서 법령을 특정할 수 없습니다. 법령 ID를 확인하세요.")
    return ids.pop()


def source(db, lid, day, inventory):
    row = db.execute("select name,mst,effective from law where id=?", (lid,)).fetchone()
    if not row:
        return None
    name, mst, effective = row
    issued = inventory.get(lid, {}).get("공포일자")
    return {
        "id": lid,
        "name": name,
        "mst": mst,
        "promulgated": issued or None,
        "effective": effective,
        "future": date.fromisoformat(effective) > date.fromisoformat(day),
        "url": f"https://www.law.go.kr/LSW/lsInfoP.do?lsiSeq={mst}&efYd={effective}",
    }


def articles(db, lid):
    return {
        n: (title, body)
        for n, title, body in db.execute(
            "select article,title,body from node where law=? and article!='*'", (lid,)
        )
    }


def deleted(row):
    return row is None or bool(re.match(r"^삭제(?:$|\s|<)", row[1].strip()))


def order(number):
    return tuple(map(int, number.split("의")))


def differences(old, new):
    removed = {n for n, r in old.items() if not deleted(r) and deleted(new.get(n))}
    added = {n for n, r in new.items() if not deleted(r) and deleted(old.get(n))}
    origins = defaultdict(list)
    targets = defaultdict(list)
    for n in sorted(removed, key=order):
        origins[old[n]].append(n)
    for n in sorted(added, key=order):
        targets[new[n]].append(n)
    counts = (Counter(old.values()), Counter(new.values()))

    def title_index(rows, numbers):
        result = defaultdict(list)
        for number in sorted(numbers, key=order):
            title = rows[number][0]
            if title:
                result[title].append(number)
        return result

    old_titles = title_index(old, removed)
    new_titles = title_index(new, added)
    paired = set()
    for n in sorted(removed, key=order):
        row = old[n]
        matches = targets[row]
        if matches and row[1].strip() and counts[0][row] == counts[1][row] == 1:
            paired.add(matches[0])
            yield "moved", n, matches[0], []
        elif matches or new_titles[row[0]]:
            yield "review", n, None, matches or new_titles[row[0]]
        else:
            yield "deleted", n, n if n in new else None, []
    for n in sorted(added - paired, key=order):
        matches = origins[new[n]] or old_titles[new[n][0]]
        yield "review" if matches else "added", n if n in old else None, n, matches
    for n in sorted(old.keys() & new.keys(), key=order):
        if not deleted(old[n]) and not deleted(new[n]) and old[n] != new[n]:
            yield "edited", n, n, []


def excerpt(rows, n, start=0):
    if n is None:
        return None
    title, body = rows[n]
    return {
        "number": n,
        "title": title,
        "text": body[start : start + 600],
        "offset": start,
        "truncated": start > 0 or len(body) > 600,
    }


def paths(db, lid, number, depth, reverse, inferred):
    left = "dst" if reverse else "src"
    sql = f"""select src,dst,kind,level,evidence from edge where {left}=?
         and dst is not null and (level='명시' or ?)"""
    result = {}

    def walk(node, chain, seen):
        for src, dst, kind, level, quote in db.execute(sql, (node, inferred)):
            target = src if reverse else dst
            if target in seen:
                continue
            path = (*chain, (src, dst))
            if path in result:
                result[path][kind, level] = quote
                continue
            if len(result) >= 20000:
                raise ValueError(
                    "인용 경로가 많습니다. 조문을 지정하거나 깊이를 줄이세요."
                )
            result[path] = {(kind, level): quote}
            if len(path) < depth:
                walk(target, path, seen | {target})

    nodes = (
        [lid + ":" + number]
        if number
        else [row[0] for row in db.execute("select id from node where law=?", (lid,))]
    )
    for node in nodes:
        walk(node, (), {node})
    return result


def compare(
    dbs,
    editions,
    inventories,
    law,
    number="",
    depth=1,
    reverse=False,
    inferred=False,
    offset=0,
    limit=10,
):
    number = number.strip().removeprefix("제").replace("조", "")
    if (
        depth not in (1, 2)
        or (depth == 2 and not number)
        or offset < 0
        or not 1 <= limit <= 25
    ):
        raise ValueError("깊이 1~2, 2단계는 조문 지정 필수, offset ≥ 0, limit 1~25")
    lid = law_id(dbs, law)
    texts = [articles(db, lid) for db in dbs]
    if number and not any(number in rows for rows in texts):
        raise Absent("두 판본 모두에 없는 조문입니다.", lid)
    items = [
        (kind, (a, b, candidates))
        for kind, a, b, candidates in differences(*texts)
        if not number or number in (a, b)
    ]
    graphs = [paths(db, lid, number, depth, reverse, inferred) for db in dbs]
    for index, kind in enumerate(("link_removed", "link_added")):
        items.extend(
            (kind, path)
            for path in sorted(graphs[index].keys() - graphs[1 - index].keys())
        )
    for path in sorted(graphs[0].keys() & graphs[1].keys()):
        if graphs[0][path].keys() != graphs[1][path].keys():
            items.append(("link_reclassified", path))
    sources = {}

    def origin(i, key):
        if (i, key) not in sources:
            sources[i, key] = source(dbs[i], key, editions[i]["as_of"], inventories[i])
        return sources[i, key]

    def describe_path(i, path):
        if path not in graphs[i]:
            return None
        return [
            {
                "src": src,
                "dst": dst,
                "evidence": [
                    {"kind": k, "level": level, "quote": quote[:300]}
                    for (k, level), quote in sorted(graphs[i][path[:j]].items())
                ],
                "source": origin(i, src.split(":")[0]),
                "target": origin(i, dst.split(":")[0]),
            }
            for j, (src, dst) in enumerate(path, 1)
        ]

    def dated(i, row):
        if row:
            row["article_effective"] = article_effective(
                dbs[i], f"{lid}:{row['number']}", editions[i]["as_of"]
            )
        return row

    def side(i):
        return {
            "edition": editions[i],
            "law": origin(i, lid),
            "upcoming": upcoming(
                dbs[i], lid, editions[i]["as_of"], number or None, limit=10, size=300
            ),
        }

    results = []
    for kind, payload in items[offset : offset + limit]:
        if kind.startswith("link_"):
            results.append(
                {
                    "change": kind,
                    "before": describe_path(0, payload),
                    "after": describe_path(1, payload),
                }
            )
        else:
            a, b, candidates = payload
            start = 0
            if kind == "edited":
                old, new = texts[0][a][1], texts[1][b][1]
                if old != new:
                    point = next(
                        (
                            j
                            for j, (x, y) in enumerate(zip(old, new, strict=False))
                            if x != y
                        ),
                        min(len(old), len(new)),
                    )
                    start = max(0, point - 120)
            results.append(
                {
                    "change": kind,
                    "before": dated(0, excerpt(texts[0], a, start)),
                    "after": dated(1, excerpt(texts[1], b, start)),
                    "possible_numbers": candidates[:25],
                    "candidate_count": len(candidates),
                }
            )
    return {
        "before": side(0),
        "after": side(1),
        "date_changes": [
            key
            for key in ("promulgated", "effective")
            if origin(0, lid)
            and origin(1, lid)
            and origin(0, lid)[key] != origin(1, lid)[key]
        ],
        "counts": dict(Counter(kind for kind, _ in items)),
        "total": len(items),
        "changes": results,
        "next_offset": offset + limit if offset + limit < len(items) else None,
        "scope": {
            "number": number,
            "reverse": reverse,
            "depth": depth,
            "inferred": inferred,
        },
        "note": "저장된 본문과 연결된 인용 경로의 차이입니다. 이동은 동일 제목·본문으로 추정하며 법적 영향은 별도 검토가 필요합니다. 시행 예정 조문(upcoming)은 비교 대상에 넣지 않고 따로 표시합니다. 조문별 시행일(article_effective)이 unknown이면 수집한 근거가 없다는 뜻입니다.",
    }


def available():
    return {
        "editions": [
            {"as_of": day, "version": item["version"]}
            for day, item in sorted(catalog().items())
        ]
    }


def archived(database, law, before, after, **options):
    versions = catalog()
    if before not in versions or after not in versions or before >= after:
        raise ValueError(
            "저장된 두 날짜를 오름차순으로 지정하세요. list_editions로 확인하세요."
        )
    chosen = [versions[before], versions[after]]
    client = storage()
    inventories = [
        load_inventory(client, os.environ["LAW_EDITION_BUCKET"], item)
        for item in chosen
    ]
    paths_ = materialize(database, chosen)
    with ExitStack() as stack:
        dbs = [
            stack.enter_context(
                closing(sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True))
            )
            for p in paths_
        ]
        editions = [{k: item[k] for k in ("as_of", "version")} for item in chosen]
        return compare(dbs, editions, inventories, law, **options)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--law")
    parser.add_argument("--before")
    parser.add_argument("--after")
    parser.add_argument("--number", default="")
    parser.add_argument("--depth", type=int, default=1)
    parser.add_argument("--inferred", action="store_true")
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--offset", type=int, default=0)
    args = parser.parse_args()
    result = (
        archived(Path("national.sqlite"), **vars(args)) if args.law else available()
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
