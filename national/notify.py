"""Bundle edition changes into replayable review notices. Never deliver or assert legal effect."""

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import tomllib
from collections import Counter
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path

from .build import SCHEMA
from .changes import Absent, articles, compare, deleted, law_id
from .edition import PINNED, catalog, materialize, storage
from .query import trace
from .refresh import load_inventory
from .relations import edges, index_names

FORMAT = 1
RELATED = 25
OPTIONS = {"depth": 1, "inferred": True, "directions": ["outgoing", "incoming"]}
REVIEW = ("unreviewed", "in_review", "reviewed")
NOTE = "검토 후보입니다. 문구 변경과 인용 경로는 법적 영향을 뜻하지 않습니다. 추론 후보는 명시적 인용과 구분해 원문에서 확인하세요."
PRIVATE = "비공개 초안은 지원하지 않습니다. 접근 권한, 저장 기간, 외부 모델 전송 여부가 결정되지 않았습니다."
LABELS = {
    "published": "공개 개정안 비교입니다. 시행 전 문안이며 현행 법령이 아닙니다.",
    "hypothetical": "가상 개정안 비교입니다. 실제 발의·공포된 문안이 아니며 현행 법령이 아닙니다.",
}
STORE = """
create table if not exists subscription(seq integer primary key autoincrement,
  subscriber text, law text, number text, active integer default 1);
create table if not exists cursor(subscriber text, law text, edition text,
  primary key(subscriber, law));
create table if not exists ledger(seq integer primary key autoincrement,
  subscriber text, subject text, notice text, type text, corrects text,
  relation text, before_state text, after_state text, report text, as_of text);
create table if not exists report(id text primary key, body text);
"""


def canonical(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def digest(data):
    text = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def tool():
    path = Path(__file__).resolve().parents[1] / "pyproject.toml"
    project = tomllib.loads(path.read_text())["project"]
    return {
        "name": project["name"],
        "version": project["version"],
        "notice_format": FORMAT,
    }


def article_number(text):
    return text.strip().removeprefix("제").replace("조", "")


def ident(manifest):
    """The fields that pin an archived edition, without freshness timestamps."""
    return {
        k: manifest[k]
        for k in ("as_of", "version", "sha256", "inventory")
        if manifest.get(k)
    }


class SqliteStore:
    """Subscriptions, per-law cursors, the sent ledger and saved reports.

    A deployment may replace this class with any object offering the same methods.
    """

    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript(STORE)

    def close(self):
        self.db.close()

    def transaction(self):
        return self.db

    def subscribe(self, subscriber, law, number=""):
        key = (subscriber, law.replace(" ", ""), article_number(number))
        if not subscriber or not key[1]:
            raise ValueError("구독자와 법령을 지정하세요.")
        with self.db:
            if not self.db.execute(
                "select 1 from subscription where subscriber=? and law=? and number=? and active",
                key,
            ).fetchone():
                self.db.execute(
                    "insert into subscription(subscriber,law,number) values(?,?,?)", key
                )

    def unsubscribe(self, subscriber, law, number=""):
        with self.db:
            return self.db.execute(
                "update subscription set active=0 where subscriber=? and law=? and number=? and active",
                (subscriber, law.replace(" ", ""), article_number(number)),
            ).rowcount

    def scopes(self):
        """Active scopes per subscriber and law. A whole-law scope covers its articles."""
        found = {}
        for subscriber, law, number in self.db.execute(
            "select subscriber,law,number from subscription where active order by subscriber,law,number"
        ):
            found.setdefault((subscriber, law), []).append(number)
        return {k: [""] if "" in v else v for k, v in found.items()}

    def cursor(self, subscriber, law):
        row = self.db.execute(
            "select edition from cursor where subscriber=? and law=?", (subscriber, law)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def advance(self, subscriber, law, edition):
        self.db.execute(
            "insert or replace into cursor values(?,?,?)",
            (subscriber, law, json.dumps(edition, ensure_ascii=False, sort_keys=True)),
        )

    def latest(self, subscriber, subject):
        row = self.db.execute(
            "select notice,before_state,after_state,as_of from ledger where subscriber=? and subject=? order by seq desc limit 1",
            (subscriber, subject),
        ).fetchone()
        return (
            dict(zip(("notice", "before_state", "after_state", "as_of"), row))
            if row
            else None
        )

    def record(self, subscriber, notice, entry, report, as_of):
        return self.db.execute(
            "insert into ledger(subscriber,subject,notice,type,corrects,relation,before_state,after_state,report,as_of) values(?,?,?,?,?,?,?,?,?,?)",
            (
                subscriber,
                notice["subject"],
                notice["id"],
                entry["type"],
                entry.get("corrects"),
                entry.get("relation"),
                notice["states"]["before"],
                notice["states"]["after"],
                report,
                as_of,
            ),
        ).lastrowid

    def save_report(self, doc):
        self.db.execute(
            "insert or ignore into report values(?,?)", (doc["id"], canonical(doc))
        )

    def report(self, key):
        row = self.db.execute("select body from report where id=?", (key,)).fetchone()
        if not row:
            raise ValueError("저장되지 않은 보고서입니다.")
        return row[0]

    def review(self, key, status, reviewer):
        if status not in REVIEW or not reviewer:
            raise ValueError(
                f"검토 상태는 {', '.join(REVIEW)} 중 하나이고 검토자가 필요합니다."
            )
        doc = json.loads(self.report(key))
        doc["review"] = {"status": status, "reviewer": reviewer}
        with self.db:
            self.db.execute(
                "update report set body=? where id=?", (canonical(doc), key)
            )

    def outbox(self, subscriber="", since=0):
        """Ledger entries joined with their notice and report metadata, in order."""
        entries = []
        docs = {}
        for seq, who, notice, kind, corrects, relation, report in self.db.execute(
            "select seq,subscriber,notice,type,corrects,relation,report from ledger where seq>? and (subscriber=? or ?='') order by seq",
            (since, subscriber, subscriber),
        ):
            if report not in docs:
                docs[report] = json.loads(self.report(report))
            doc = docs[report]
            result = doc["result"]
            entries.append(
                {
                    "seq": seq,
                    "subscriber": who,
                    "type": kind,
                    "corrects": corrects,
                    "relation": relation,
                    "notice": next(
                        n
                        for n in result["notices"] + result["inferred_candidates"]
                        if n["id"] == notice
                    ),
                    "report": {k: doc[k] for k in ("id", "tool", "inputs", "review")},
                    "note": NOTE,
                }
            )
        return entries


@contextmanager
def opened(database, manifests):
    """Open exactly the recorded editions, as the MCP comparison does."""
    for manifest in manifests:
        if manifest["version"] != PINNED["version"] and "sha256" not in manifest:
            raise ValueError("판본 체크섬이 기록되지 않아 같은 판본을 열 수 없습니다.")
    inventories = [
        load_inventory(storage(), os.environ["LAW_EDITION_BUCKET"], manifest)
        if manifest.get("inventory")
        else {}
        for manifest in manifests
    ]
    with ExitStack() as stack:
        dbs = [
            stack.enter_context(
                closing(sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True))
            )
            for p in materialize(database, manifests)
        ]
        editions = [{k: m[k] for k in ("as_of", "version")} for m in manifests]
        yield dbs, editions, inventories


def collect(pair, law, number, reverse):
    pages = []
    offset = 0
    while offset is not None:
        page = compare(
            *pair,
            law,
            number=number,
            reverse=reverse,
            inferred=True,
            offset=offset,
            limit=25,
        )
        pages.append(page)
        offset = page["next_offset"]
    return pages[0], [change for page in pages for change in page["changes"]]


def explicit(path):
    """The path as an explicit-only comparison would see it."""
    if path is None:
        return None
    kinds = [
        sorted(e["kind"] for e in step["evidence"] if e["level"] == "명시")
        for step in path
    ]
    return kinds if all(kinds) else None


def link_state(path):
    if path is None:
        return "absent"
    return digest([[[e["kind"], e["level"]] for e in s["evidence"]] for s in path])


def text_state(row):
    return "absent" if deleted(row) else digest(list(row))


def related(db, edition, key):
    """Articles that cite the changed article: what a reviewer reads next."""
    found = trace(db, key, reverse=True, depth=1, inferred=True, limit=RELATED)
    rows = [
        {k: step[k] for k in ("id", "law", "article", "kind", "level")}
        | {"quote": (step["quote"] or "")[:300]}
        for (step,) in found["paths"]
    ]
    return {
        "edition": edition["version"],
        "article": key,
        "citing_explicit": [r for r in rows if r["level"] == "명시"],
        "citing_inferred": [r for r in rows if r["level"] != "명시"],
        "truncated": found["truncated"],
    }


def build(pair, law, number="", graphs=None):
    """Every change in scope as one notice per subject, identified by its content."""
    dbs, editions, _ = pair
    graphs = graphs or dbs
    head, changes = collect(pair, law, number, False)
    changes += collect(pair, law, number, True)[1]
    sides = [head["before"]["law"], head["after"]["law"]]
    lid = (sides[1] or sides[0])["id"]
    texts = [articles(db, lid) for db in dbs]
    notices = {}

    def add(subject, change, basis, old, new, **body):
        notices.setdefault(
            subject,
            {
                "id": digest([subject, old, new])[:32],
                "subject": subject,
                "change": change,
                "basis": basis,
                "states": {"before": old, "after": new},
                **body,
            },
        )

    if head["date_changes"]:
        dates = [[s["promulgated"], s["effective"]] for s in sides]
        add(
            f"dates:{lid}",
            "dates",
            "dates",
            digest(dates[0]),
            digest(dates[1]),
            before=sides[0],
            after=sides[1],
            changed=head["date_changes"],
        )
    for item in changes:
        kind = item["change"]
        if kind.startswith("link_"):
            path = item["after"] or item["before"]
            add(
                "link:" + ">".join([path[0]["src"], *(s["dst"] for s in path)]),
                kind,
                "explicit"
                if explicit(item["before"]) != explicit(item["after"])
                else "inferred",
                link_state(item["before"]),
                link_state(item["after"]),
                before=item["before"],
                after=item["after"],
            )
            continue
        a = item["before"] and item["before"]["number"]
        b = item["after"] and item["after"]["number"]
        n = b if a is None else a
        after = text_state(texts[1].get(n))
        if kind == "moved":
            after = digest(["moved", b])
        elif kind == "review":
            after = digest(["review", b, item["possible_numbers"], after])
        cited = [related(graphs[1], editions[1], f"{lid}:{n if b is None else b}")]
        if a is not None and kind in ("moved", "deleted", "review"):
            cited.insert(0, related(graphs[0], editions[0], f"{lid}:{a}"))
        add(
            f"text:{lid}:{n}",
            kind,
            "text",
            text_state(texts[0].get(n)),
            after,
            before=item["before"],
            after=item["after"],
            possible_numbers=item["possible_numbers"],
            candidate_count=item["candidate_count"],
            related=cited,
        )
    return head, list(notices.values())


def report(pair, inputs, graphs=None, **extra):
    """A document that depends only on its recorded inputs and the tool version."""
    head, notices = build(pair, inputs["law"], inputs["number"], graphs)
    result = {
        "before": head["before"],
        "after": head["after"],
        "date_changes": head["date_changes"],
        "counts": dict(Counter(n["basis"] for n in notices)),
        "notices": [n for n in notices if n["basis"] != "inferred"],
        "inferred_candidates": [n for n in notices if n["basis"] == "inferred"],
        "note": NOTE,
    }
    return {
        "id": digest([tool(), inputs])[:32],
        "tool": tool(),
        "inputs": inputs,
        "review": {"status": REVIEW[0]},
        **extra,
        "result": result,
        "result_sha256": digest(result),
    }


def between(database, law, number, manifests):
    inputs = {
        "kind": "editions",
        "law": law,
        "number": number,
        "editions": [ident(m) for m in manifests],
        "options": OPTIONS,
    }
    with opened(database, inputs["editions"]) as pair:
        return report(pair, inputs)


def deliver(store, subscriber, doc):
    """Record only what this subscriber has not been told. Return ledger numbers."""
    as_of = doc["inputs"]["editions"][1]["as_of"]
    sent = []
    result = doc["result"]
    for notice in result["notices"] + result["inferred_candidates"]:
        last = store.latest(subscriber, notice["subject"])
        entry = {"type": "new"}
        if last:
            state = notice["states"]["after"]
            if last["after_state"] == state or last["as_of"] > as_of:
                continue
            entry = {
                "type": "correction",
                "corrects": last["notice"],
                "relation": "reverted" if state == last["before_state"] else "revised",
            }
        sent.append(store.record(subscriber, notice, entry, doc["id"], as_of))
    return sent


def run(database, store, after, before=""):
    """Advance every active subscription to one archived edition, once."""
    versions = catalog()
    if after not in versions or (before and before not in versions):
        raise ValueError(
            "저장된 판본 날짜를 지정하세요. national.changes로 확인하세요."
        )
    target = ident(versions[after])
    cache = {}
    outcome = {"edition": target, "outbox": [], "skipped": [], "errors": []}
    for (subscriber, law), numbers in store.scopes().items():
        who = {"subscriber": subscriber, "law": law}
        start = store.cursor(subscriber, law) or (before and ident(versions[before]))
        if not start:
            with store.transaction():
                store.advance(subscriber, law, target)
            outcome["skipped"].append(who | {"reason": "baseline"})
            continue
        if start["as_of"] > after or start["version"] == target["version"]:
            outcome["skipped"].append(who | {"reason": "already_processed"})
            continue
        try:
            docs = []
            for number in numbers:
                key = (law, number, start["version"])
                try:
                    if key not in cache:
                        cache[key] = between(database, law, number, [start, target])
                except Absent as gone:
                    # An article whose removal was already reported stays absent.
                    # That is no change. A number never seen is still an error.
                    if not store.latest(subscriber, f"text:{gone.law}:{number}"):
                        raise
                    continue
                docs.append(cache[key])
        except ValueError as error:
            outcome["errors"].append(who | {"numbers": numbers, "error": str(error)})
            continue
        with store.transaction():
            sent = []
            for doc in docs:
                store.save_report(doc)
                sent += deliver(store, subscriber, doc)
            store.advance(subscriber, law, target)
        if sent:
            outcome["outbox"] += [
                e for e in store.outbox(subscriber, sent[0] - 1) if e["seq"] in sent
            ]
    return outcome


def checked(spec):
    """Accept only a declared-public amendment text. Refuse anything else."""
    if not isinstance(spec, dict) or spec.get("visibility") != "public":
        raise ValueError(PRIVATE)
    extra = spec.keys() - {"law", "visibility", "kind", "source", "articles"}
    source = spec.get("source") or {}
    if (
        extra
        or spec.get("kind") not in LABELS
        or not isinstance(spec.get("law"), str)
        or not isinstance(source, dict)
        or not spec.get("articles")
    ):
        raise ValueError(
            "law, visibility, kind(published|hypothetical), source, articles만 지정하세요."
        )
    if spec["kind"] == "published" and not re.match(
        r"https?://", str(source.get("url", ""))
    ):
        raise ValueError("공개 개정안은 source.url에 공개 출처 주소가 필요합니다.")
    seen = set()
    for item in spec["articles"]:
        item = item if isinstance(item, dict) else {}
        number = article_number(str(item.get("number", "")))
        text = item.get("text")
        if (
            not re.fullmatch(r"\d+(의\d+)*", number)
            or number in seen
            or item.keys() - {"number", "title", "text", "delete"}
            or bool(item.get("delete")) == bool(text)
            or not isinstance(text or "", str)
        ):
            raise ValueError(
                "조문마다 고유한 number와 text 또는 delete 중 하나를 지정하세요."
            )
        seen.add(number)


def amended(rows, items):
    result = {number: (number, title, body) for number, title, body in rows}
    for item in items:
        number = article_number(str(item["number"]))
        title = result.get(number, (number, "", ""))[1]
        if item.get("delete"):
            if number not in result:
                raise ValueError("현행 판본에 없는 조문은 삭제할 수 없습니다.")
            result[number] = (number, title, "삭제")
        else:
            result[number] = (number, item.get("title", title), item["text"])
    return list(result.values())


def subset(db, lid, rows, laws, names, known):
    """One law rebuilt with the archive's own citation extractor, plus incoming links."""
    out = sqlite3.connect(":memory:")
    out.executescript(SCHEMA)
    out.executemany(
        "insert into law values(?,?,?,?,?,?,?)", db.execute("select * from law")
    )
    nodes = [(f"{lid}:{n}", lid, n, t, b) for n, t, b in [("*", "", ""), *rows]]
    out.executemany("insert into node values(?,?,?,?,?)", nodes)
    row = "insert into edge values(?,?,?,?,?,?)"
    out.executemany(row, edges(laws, rows, lid, names, known | {n[0] for n in nodes}))
    bounds = (lid + ":", lid + ";")
    out.executemany(
        row,
        db.execute(
            "select * from edge where dst>=? and dst<? and not (src>=? and src<?)",
            bounds * 2,
        ),
    )
    return out


def amendment(database, spec, manifest=None, as_of=""):
    """Compare a public amendment text with one edition, chosen as the MCP path does."""
    checked(spec)
    if manifest is None:
        versions = catalog()
        if as_of and as_of not in versions:
            raise ValueError(
                "저장되지 않은 판본입니다. 사용 가능한 기준일을 확인하세요."
            )
        manifest = versions[as_of] if as_of else next(reversed(versions.values()))
    inputs = {
        "kind": "amendment",
        "law": spec["law"],
        "number": "",
        "editions": [ident(manifest)],
        "amendment": spec,
        "options": OPTIONS,
    }
    linked = (
        "select src,dst,kind,level from edge where src>=? and src<? and dst is not null"
    )
    with opened(database, inputs["editions"]) as ((db,), (edition,), (inventory,)):
        lid = law_id([db], spec["law"])
        laws = {
            key: {
                "법령명한글": name,
                "법령약칭명": inventory.get(key, {}).get("법령약칭명", ""),
            }
            for key, name in db.execute("select id,name from law")
        }
        names = index_names(laws)
        known = {key for (key,) in db.execute("select id from node")}
        rows = db.execute(
            "select article,title,body from node where law=? and article!='*' order by rowid",
            (lid,),
        ).fetchall()
        proposed = edition | {
            "version": f"{edition['version']}+amendment-{digest(spec)[:12]}",
            "not_in_force": True,
        }
        with (
            closing(subset(db, lid, rows, laws, names, known)) as old,
            closing(
                subset(db, lid, amended(rows, spec["articles"]), laws, names, known)
            ) as new,
        ):
            bounds = (lid + ":", lid + ";")
            stored = set(db.execute(linked, bounds))
            rebuilt = set(old.execute(linked, bounds))
            return report(
                ([old, new], [edition, proposed], [inventory] * 2),
                inputs,
                graphs=[db, db],
                amendment={
                    "kind": spec["kind"],
                    "hypothetical": spec["kind"] == "hypothetical",
                    "label": LABELS[spec["kind"]],
                    "graph_check": {
                        "stored_links": len(stored),
                        "not_rebuilt": len(stored - rebuilt),
                        "only_rebuilt": len(rebuilt - stored),
                        "note": "개정 전후 모두 같은 추출 규칙으로 이 법령의 인용을 다시 계산했습니다. not_rebuilt가 0이 아니면 약칭 인용 등 저장된 연결 일부의 변화가 보고되지 않을 수 있습니다. 다른 법령이 신설 조문을 인용하는 연결은 계산하지 않습니다.",
                    },
                },
            )


def replay(database, text):
    """Regenerate a saved report from its recorded inputs. Return it and whether it matches."""
    doc = json.loads(text)
    if doc["tool"] != tool():
        raise ValueError(
            f"기록된 도구 버전 {doc['tool']}과 현재 {tool()}이 다릅니다. 같은 버전으로 재현하세요."
        )
    inputs = doc["inputs"]
    if inputs["kind"] == "amendment":
        fresh = amendment(database, inputs["amendment"], inputs["editions"][0])
    else:
        fresh = between(database, inputs["law"], inputs["number"], inputs["editions"])
    fresh["review"] = doc["review"]
    fresh = canonical(fresh)
    return fresh, fresh == text


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", default="notices.sqlite")
    parser.add_argument("--database", type=Path, default=Path("national.sqlite"))
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("subscribe", "unsubscribe"):
        sub = commands.add_parser(name)
        sub.add_argument("subscriber")
        sub.add_argument("law")
        sub.add_argument("numbers", nargs="*", default=[""])
    commands.add_parser("subscriptions")
    sub = commands.add_parser("run")
    sub.add_argument("--after", required=True)
    sub.add_argument("--before", default="")
    sub = commands.add_parser("outbox")
    sub.add_argument("--subscriber", default="")
    sub.add_argument("--since", type=int, default=0)
    commands.add_parser("export").add_argument("report")
    sub = commands.add_parser("review")
    sub.add_argument("report")
    sub.add_argument("status", choices=REVIEW)
    sub.add_argument("--reviewer", required=True)
    commands.add_parser("replay").add_argument("file", type=Path)
    sub = commands.add_parser("amendment")
    sub.add_argument("spec", type=Path)
    sub.add_argument("--as-of", default="")
    args = parser.parse_args(argv)
    if args.command == "replay":
        fresh, same = replay(args.database, args.file.read_text())
        sys.stdout.write(fresh)
        if not same:
            sys.exit("재현한 보고서가 입력 파일과 다릅니다.")
        return
    if args.command == "amendment":
        spec = json.loads(args.spec.read_text())
        sys.stdout.write(canonical(amendment(args.database, spec, as_of=args.as_of)))
        return
    with closing(SqliteStore(args.store)) as store:
        if args.command in ("subscribe", "unsubscribe"):
            for number in args.numbers:
                getattr(store, args.command)(args.subscriber, args.law, number)
        if args.command == "review":
            store.review(args.report, args.status, args.reviewer)
        if args.command in ("export", "review"):
            sys.stdout.write(store.report(args.report))
        elif args.command == "run":
            sys.stdout.write(
                canonical(run(args.database, store, args.after, args.before))
            )
        elif args.command == "outbox":
            sys.stdout.write(canonical(store.outbox(args.subscriber, args.since)))
        else:
            scopes = [
                {"subscriber": who, "law": law, "numbers": numbers}
                for (who, law), numbers in store.scopes().items()
            ]
            sys.stdout.write(canonical(scopes))


if __name__ == "__main__":
    main()
