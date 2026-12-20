"""Article effective dates and upcoming text. Synthetic statutes only, no network."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from xml.etree.ElementTree import fromstring

from national.build import INDEXES, SCHEMA, build
from national.changes import compare
from national.collect import upcoming
from national.effective import article_effective, read_article
from national.effective import upcoming as upcoming_report
from national.refresh import activate, refresh, stage, verify
from national.sync import official, save, split
from national.sync import upcoming as fetch_upcoming
from tests.test_refresh import Objects, law

CURRENT = "20260101"
LATER = "20270401"


def unit(number, text, changed, day, kind="조문"):
    mark = f"<조문변경여부>{changed}</조문변경여부>" if changed else ""
    return (
        f"<조문단위><조문번호>{number}</조문번호><조문여부>{kind}</조문여부>"
        f"<조문제목>제목</조문제목><조문시행일자>{day}</조문시행일자>{mark}"
        f"<조문내용>제{number}조(제목) {text}</조문내용></조문단위>"
    )


def body(lid, day, units):
    return fromstring(
        f"<법령><기본정보><법령ID>{lid}</법령ID><시행일자>{day}</시행일자></기본정보>"
        f"<조문>{''.join(units)}</조문></법령>"
    )


def listing(*rows, total=None, status="시행예정"):
    items = "".join(
        f"<law><법령ID>{lid}</법령ID><법령일련번호>{mst}</법령일련번호>"
        f"<법령명한글>{name}</법령명한글><시행일자>{day}</시행일자>"
        f"<공포일자>20260331</공포일자><제개정구분명>일부개정</제개정구분명>"
        f"<현행연혁코드>{status}</현행연혁코드></law>"
        for lid, mst, day, name in rows
    )
    count = len(rows) if total is None else total
    return fromstring(f"<LawSearch><totalCnt>{count}</totalCnt>{items}</LawSearch>")


def version(lid, mst, day, name="다른법"):
    return {
        "법령ID": lid,
        "법령일련번호": mst,
        "법령명한글": name,
        "시행일자": day,
        "공포일자": "20260331",
        "제개정구분명": "일부개정",
    }


def legacy(path, laws):
    """An edition in the layout published before article dates were collected."""
    with closing(sqlite3.connect(path)) as db:
        db.executescript(SCHEMA)
        for lid, row in laws.items():
            db.execute(
                "insert into law values (?,?,?,?,?,?,'git')",
                (lid, row["법령명한글"], "법률", "1000", CURRENT, "예시"),
            )
            db.execute("insert into node values (?,?,'*','','')", (lid + ":*", lid))
            db.execute(
                "insert into node values (?,?,'1','제목','현행 본문')",
                (lid + ":1", lid),
            )
        db.executescript(INDEXES)
        db.commit()


class CollectionTests(unittest.TestCase):
    def test_article_marks_are_read_but_not_spread(self):
        root = body(
            "000002",
            LATER,
            [
                unit("1", "그대로", "N", LATER),
                unit("2", "바뀜", "Y", LATER),
                unit("3", "표시 없음", "", LATER),
                unit("9", "장 제목", "Y", LATER, kind="전문"),
            ],
        )
        with patch("national.sync.api", return_value=root) as api:
            rows = official(version("000002", "2000", LATER))
        api.assert_called_once_with(
            "lawService", target="eflaw", MST="2000", efYd=LATER
        )
        self.assertEqual(
            rows,
            [
                ["1", "제목", "그대로", LATER, "N"],
                ["2", "제목", "바뀜", LATER, "Y"],
                ["3", "제목", "표시 없음", LATER, ""],
            ],
        )
        text, dates = split(rows)
        self.assertEqual(text[1], ["2", "제목", "바뀜"])
        self.assertEqual(dates["1"], [LATER, "N"])
        # Rows from a source without dates produce no date record at all.
        self.assertEqual(split([["1", "제목", "본문"]]), ([["1", "제목", "본문"]], {}))

    def test_upcoming_list_keys_versions_by_effective_date(self):
        pages = [
            listing(("000002", "2000", LATER, "다른법"), total=101),
            listing(("000002", "2000", "20280101", "다른법"), total=101),
        ]
        # One promulgation takes effect on two dates. Both stay distinct.
        pages[0][1:1] = [pages[0][1]] * 99
        with (
            patch("national.collect.api", side_effect=pages) as api,
            patch("national.collect.time.sleep"),
        ):
            rows = upcoming()
        self.assertEqual(api.call_args.kwargs["nw"], 2)
        self.assertEqual(api.call_args.kwargs["target"], "eflaw")
        self.assertEqual(list(rows), [f"000002-2000-{LATER}", "000002-2000-20280101"])
        self.assertEqual(rows[f"000002-2000-{LATER}"]["공포일자"], "20260331")

    def test_upcoming_list_rejects_unexpected_answers(self):
        for root in (
            listing(("000002", "2000", LATER, "다른법"), status="현행"),
            listing(("000002", "2000", LATER, "다른법"), total=2),
            fromstring(
                "<Response><msg>사용자 검증 실패 private-value</msg></Response>"
            ),
        ):
            with (
                patch("national.collect.api", return_value=root),
                patch("national.collect.time.sleep"),
                self.assertRaises(ValueError) as error,
            ):
                upcoming()
            self.assertNotIn("private-value", str(error.exception))
        with patch("national.collect.api", return_value=listing()):
            self.assertEqual(upcoming(), {})

    def test_batch_leaves_the_rest_pending_and_failures_marked(self):
        rows = {
            f"00000{i}-2000-{LATER}": version(f"00000{i}", "2000", LATER)
            for i in (2, 3, 4, 5)
        }
        first, broken, third, last = rows
        stored = {
            first: {"status": "collected", "rows": [["7", "", "보관", LATER, "Y"]]},
            broken: {"status": "failed", "rows": []},
        }

        def fetch(row):
            if row["법령ID"] == "000003":
                raise ValueError("no article")
            return [
                ["1", "제목", "유지", LATER, "N"],
                ["2", "제목", "변경", LATER, "Y"],
            ]

        with (
            patch("national.sync.official", side_effect=fetch) as api,
            patch("national.sync.time.sleep"),
            patch("builtins.print"),
        ):
            result = fetch_upcoming(rows, stored, limit=2)
            # An untried version is fetched before one that failed earlier.
            self.assertEqual(
                {call.args[0]["법령ID"] for call in api.call_args_list},
                {"000004", "000005"},
            )
            self.assertEqual(
                fetch_upcoming(rows, stored, limit=3)[broken]["status"], "failed"
            )
        self.assertEqual(result[first]["rows"], stored[first]["rows"])
        self.assertEqual(result[third]["rows"], [["2", "제목", "변경", LATER, "Y"]])
        self.assertEqual(
            result[broken], rows[broken] | {"status": "pending", "rows": []}
        )
        with (
            patch("national.sync.official", return_value=[["1", "제목", "본문"]]),
            patch("national.sync.time.sleep"),
            patch("builtins.print"),
        ):
            undated = fetch_upcoming({last: rows[last]}, {})
        self.assertEqual(undated[last]["status"], "failed")


class EditionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = Objects()
        self.laws = {
            "000001": law("000001", "기본법"),
            "000002": law("000002", "다른법"),
        }
        self.old = self.root / "old.sqlite"
        legacy(self.old, self.laws)
        self.first = stage(self.store, "test", self.old, self.laws, self.root)
        activate(self.store, "test", self.first, None)
        self.key = f"000002-2000-{LATER}"
        self.new_law = f"000009-9000-{LATER}"
        self.listing = {
            self.key: version("000002", "2000", LATER),
            self.new_law: version("000009", "9000", LATER, "새로운법"),
        }
        self.enterContext(patch("national.sync.time.sleep"))
        self.enterContext(patch("builtins.print"))
        self.calls = []

    def fetch(self, row):
        self.calls.append((row["법령ID"], row["법령일련번호"], row["시행일자"]))
        day = row["시행일자"]
        if row["법령ID"] == "000009":
            return [["1", "목적", "새 법의 목적", day, "Y"]]
        if day == LATER:
            return [
                ["1", "제목", "현행 본문", day, "N"],
                ["2", "신설", "나중에 시행하는 조문", day, "Y"],
                ["3", "미표시", "표시 없는 조문", day, ""],
            ]
        return [
            ["1", "제목", "바뀐 현행 본문", day, "Y"],
            ["4", "유지", "유지된 조문", day, "N"],
        ]

    def run_refresh(self, laws, listing, name):
        work = self.root / name
        work.mkdir()
        answer = (
            {"return_value": listing}
            if listing is not None
            else {"side_effect": OSError("offline")}
        )
        with (
            patch("national.refresh.inventory", return_value=laws),
            patch("national.refresh.upcoming", **answer),
            patch("national.sync.official", side_effect=self.fetch),
        ):
            return refresh(self.store, "test", work), work / "next.sqlite"

    def test_refresh_keeps_upcoming_apart_and_completes_later(self):
        # First run after an edition without the data. The list alone triggers it.
        with patch("national.refresh.fetch_upcoming", wraps=fetch_upcoming) as batch:
            batch.side_effect = lambda rows, stored: fetch_upcoming(rows, stored, 1)
            one, path = self.run_refresh(self.laws, self.listing, "one")
        self.assertEqual(self.calls, [("000002", "2000", LATER)])
        self.assertEqual(one["upcoming"]["pending"], 1)
        self.assertNotEqual(one["sha256"], self.first["sha256"])
        verify(path, self.laws)
        with closing(sqlite3.connect(path)) as db:
            # Current queries see current text only.
            self.assertEqual(
                db.execute(
                    "select article,body from node where law='000002' and article!='*'"
                ).fetchall(),
                [("1", "현행 본문")],
            )
            self.assertEqual(
                db.execute("select article,changed from upcoming_node").fetchall(),
                [("2", "Y"), ("3", "")],
            )
            # Unchanged laws came from an edition without dates. Nothing is invented.
            self.assertEqual(db.execute("select * from article_date").fetchall(), [])
            report = upcoming_report(db, "000009", "2026-12-18")
            self.assertEqual(report["status"], "partial")
            self.assertEqual(report["held_versions"], [self.new_law])
            self.assertEqual(report["articles"], [])
            with self.assertRaisesRegex(ValueError, "보류"):
                read_article(db, "2026-12-18", "새로운법", "1", self.new_law)

        # The pending version is completed without fetching the stored one again.
        two, path = self.run_refresh(self.laws, self.listing, "two")
        self.assertEqual(self.calls[1:], [("000009", "9000", LATER)])
        self.assertEqual(two["upcoming"]["pending"], 0)
        self.assertEqual(two["upcoming"]["inventory"], one["upcoming"]["inventory"])
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(
                db.execute("select count(*) from upcoming_node").fetchone()[0], 3
            )
            text = read_article(db, "2026-12-18", "새로운법", "제1조", self.new_law)
            self.assertEqual(text["listing"], "시행예정")
            self.assertEqual(text["body"], "새 법의 목적")
            self.assertEqual(text["article_effective"]["date"], LATER)
            self.assertTrue(text["article_effective"]["future"])
            with self.assertRaisesRegex(ValueError, self.new_law):
                read_article(db, "2026-12-18", "새로운법", "1")

        # Same lists: only the confirmation time moves. No fetch, no new edition.
        three, _ = self.run_refresh(self.laws, self.listing, "three")
        self.assertEqual(three["sha256"], two["sha256"])
        self.assertGreater(three["checked_at"], two["checked_at"])
        self.assertEqual(len(self.calls), 2)

        # The upcoming list is unreachable while a current law changes. The current
        # edition is still published and the stored upcoming data keeps its time.
        changed = {
            **self.laws,
            "000002": self.laws["000002"] | {"법령일련번호": "1001"},
        }
        four, path = self.run_refresh(changed, None, "four")
        self.assertEqual(self.calls[2:], [("000002", "1001", "20260101")])
        self.assertEqual(four["upcoming"], two["upcoming"])
        with closing(sqlite3.connect(path)) as db:
            meta = json.loads(
                db.execute("select value from meta where key='upcoming'").fetchone()[0]
            )
            self.assertEqual(meta["collected_at"], two["checked_at"])
            self.assertEqual(meta["versions"], 2)
            self.assertEqual(
                article_effective(db, "000002:1", "2026-12-18")["date"], "20260101"
            )
            self.assertEqual(
                article_effective(db, "000002:4", "2026-12-18")["status"], "unknown"
            )

        # Article dates survive a rebuild that does not fetch that law again.
        other = {**changed, "000001": changed["000001"] | {"법령일련번호": "1002"}}
        _, path = self.run_refresh(other, None, "five")
        self.assertEqual(self.calls[3:], [("000001", "1002", "20260101")])
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(
                db.execute(
                    "select effective,changed from article_date where node='000002:4'"
                ).fetchone(),
                ("20260101", "N"),
            )

        # A version that left the upcoming list is dropped with its articles.
        six, path = self.run_refresh(other, {self.key: self.listing[self.key]}, "six")
        self.assertNotEqual(six["upcoming"]["inventory"], two["upcoming"]["inventory"])
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(
                db.execute("select distinct version from upcoming_node").fetchall(),
                [(self.key,)],
            )

    def test_manifest_names_one_stored_upcoming_article_for_deployment_checks(self):
        result, path = self.run_refresh(self.laws, self.listing, "one")
        sample = result["upcoming"]["sample"]
        self.assertEqual(
            sample,
            {"law": "000002", "version": self.key, "number": "2", "current": True},
        )
        with closing(sqlite3.connect(path)) as db:
            text = read_article(
                db, result["as_of"], sample["law"], sample["number"], sample["version"]
            )
        self.assertEqual(text["listing"], "시행예정")
        only_new = {self.new_law: self.listing[self.new_law]}
        result, _ = self.run_refresh(self.laws, only_new, "two")
        self.assertEqual(
            result["upcoming"]["sample"],
            {"law": "000009", "version": self.new_law, "number": "1", "current": False},
        )

    def test_unreachable_list_does_not_block_or_invent(self):
        result, _ = self.run_refresh(self.laws, None, "one")
        self.assertEqual(result["sha256"], self.first["sha256"])
        self.assertNotIn("upcoming", result)
        self.assertEqual(self.calls, [])

    def test_list_unreachable_for_two_days_fails_after_publishing(self):
        start = datetime(2026, 1, 1, tzinfo=UTC)

        def at(hours, listing, name):
            with patch("national.refresh.datetime", wraps=datetime) as clock:
                clock.now.return_value = start + timedelta(hours=hours)
                return self.run_refresh(self.laws, listing, name)[0]

        first = at(0, None, "one")
        self.assertEqual(first["upcoming_held_since"], start.isoformat())
        self.assertEqual(at(47, None, "two")["upcoming_held_since"], start.isoformat())
        with self.assertRaisesRegex(RuntimeError, "Upcoming inventory unavailable"):
            at(48, None, "three")
        published = json.loads(self.store.rows["current.json"])
        self.assertEqual(
            published["checked_at"], (start + timedelta(hours=48)).isoformat()
        )
        self.assertEqual(published["sha256"], self.first["sha256"])
        recovered = at(49, self.listing, "four")
        self.assertNotIn("upcoming_held_since", recovered)
        self.assertNotIn("upcoming_held_since", at(200, self.listing | {}, "five"))

    def test_damaged_upcoming_rows_are_not_published(self):
        work = self.root / "work"
        (work / "cache").mkdir(parents=True)
        (work / "list.json").write_text(json.dumps(self.laws))
        for lid, row in self.laws.items():
            save(work / "cache", lid, row, "eflaw", [["1", "제목", "본문"]])
        path = work / "db.sqlite"
        with closing(sqlite3.connect(path)) as db:
            build(db, work)
            db.execute(
                "insert into upcoming_node values ('missing','000002','1','','',?,'Y')",
                (LATER,),
            )
            db.commit()
        with self.assertRaisesRegex(ValueError, "upcoming"):
            verify(path, self.laws)

    def test_reports_dates_as_known_future_or_unknown(self):
        _, path = self.run_refresh(self.laws, self.listing, "one")
        changed = {
            **self.laws,
            "000002": self.laws["000002"] | {"법령일련번호": "1001"},
        }
        _, path = self.run_refresh(changed, self.listing, "two")
        with (
            closing(sqlite3.connect(self.old)) as before,
            closing(sqlite3.connect(path)) as after,
        ):
            days = [
                {"as_of": "2025-12-31", "version": "old"},
                {"as_of": "2026-12-18", "version": "new"},
            ]
            inventories = [{"000002": {"공포일자": "20250601"}}] * 2
            report = compare([before, after], days, inventories, "다른법")
            # The older edition opens and compares. Its gaps are stated, not filled.
            self.assertEqual(report["before"]["upcoming"]["status"], "unknown")
            self.assertEqual(report["before"]["upcoming"]["articles"], [])
            self.assertEqual(report["counts"], {"added": 1, "edited": 1})
            edited = next(c for c in report["changes"] if c["change"] == "edited")
            self.assertEqual(edited["before"]["article_effective"]["status"], "unknown")
            self.assertIsNone(edited["before"]["article_effective"]["date"])
            self.assertEqual(
                edited["after"]["article_effective"],
                edited["after"]["article_effective"]
                | {"date": "20260101", "status": "known", "future": False},
            )
            added = next(c for c in report["changes"] if c["change"] == "added")
            self.assertEqual(added["after"]["number"], "4")
            self.assertEqual(added["after"]["article_effective"]["status"], "unknown")

            later = report["after"]["upcoming"]
            self.assertEqual(later["status"], "collected")
            self.assertEqual(later["total"], 2)
            marked, unmarked = later["articles"]
            # Three different dates: promulgation, the current law, the article.
            self.assertEqual(report["after"]["law"]["promulgated"], "20250601")
            self.assertEqual(report["after"]["law"]["effective"], "20260101")
            self.assertFalse(report["after"]["law"]["future"])
            self.assertEqual(marked["promulgated"], "20260331")
            self.assertEqual(marked["article_effective"]["date"], LATER)
            self.assertTrue(marked["article_effective"]["future"])
            self.assertEqual(unmarked["article_effective"]["status"], "unknown")
            self.assertIsNone(unmarked["article_effective"]["future"])
            scoped = compare([before, after], days, inventories, "다른법", number="1")
            self.assertEqual(scoped["after"]["upcoming"]["total"], 0)
            self.assertEqual(len(scoped["after"]["upcoming"]["versions"]), 1)

            # A placeholder year is shown as received and never read as a date.
            after.execute(
                "insert into upcoming_law values ('k','000002','3000','99990101','20260901','다른법','일부개정','collected')"
            )
            after.execute(
                "insert into upcoming_node values ('k','000002','8','','미정','99990101','Y')"
            )
            open_ended = upcoming_report(after, "000002", "2026-12-18")
            self.assertEqual(open_ended["versions"][-1]["effective"], "99990101")
            self.assertIsNone(open_ended["versions"][-1]["future"])
            self.assertEqual(
                open_ended["articles"][-1]["article_effective"] | {"basis": ""},
                {"date": None, "status": "unknown", "future": None, "basis": ""},
            )
            self.assertIn(
                "9999", open_ended["articles"][-1]["article_effective"]["basis"]
            )
            after.rollback()

            # Once that day has passed the stored date no longer reads as upcoming.
            passed = upcoming_report(after, "000002", "2027-04-01")
            self.assertFalse(passed["articles"][0]["article_effective"]["future"])
            self.assertFalse(passed["versions"][0]["future"])

            current = read_article(after, "2026-12-18", "다른법", "1")
            self.assertEqual(current["listing"], "현행")
            self.assertEqual(current["body"], "바뀐 현행 본문")
            self.assertEqual(current["effective"], "20260101")
            self.assertEqual(current["article_effective"]["date"], "20260101")
            self.assertEqual(current["upcoming"]["total"], 0)
            with self.assertRaisesRegex(ValueError, self.key):
                read_article(after, "2026-12-18", "다른법", "2")
            text = read_article(after, "2026-12-18", "다른법", "2", self.key)
            self.assertEqual(text["body"], "나중에 시행하는 조문")
            self.assertEqual(text["effective"], LATER)
            with self.assertRaisesRegex(ValueError, "표시되지 않은"):
                read_article(after, "2026-12-18", "다른법", "1", self.key)
            with self.assertRaisesRegex(ValueError, "저장된 시행 예정 판본"):
                read_article(after, "2026-12-18", "다른법", "2", "000002-1-20990101")

            old = read_article(before, "2025-12-31", "다른법", "1")
            self.assertEqual(old["body"], "현행 본문")
            self.assertEqual(old["article_effective"]["status"], "unknown")
            self.assertEqual(old["upcoming"]["status"], "unknown")
            with self.assertRaisesRegex(ValueError, "저장된 시행 예정 판본"):
                read_article(before, "2025-12-31", "다른법", "2", self.key)
