import sqlite3
import unittest
from unittest.mock import patch

from national.build import SCHEMA
from national.changes import archived, compare, differences
from national.refresh import remember


class EditionDiffTests(unittest.TestCase):
    def setUp(self):
        self.dbs = [sqlite3.connect(":memory:") for _ in range(2)]
        self.days = [
            {"as_of": "2026-12-13", "version": "one"},
            {"as_of": "2026-12-18", "version": "two"},
        ]
        self.inventory = [{"000001": {"공포일자": "20260601"}}] * 2
        for i, db in enumerate(self.dbs):
            self.addCleanup(db.close)
            db.executescript(SCHEMA)
            db.execute(
                "insert into law values ('000001','예시법','법률',?,?,'','eflaw')",
                (str(i + 10), ["20260602", "20270101"][i]),
            )
            for n in range(1, 6):
                db.execute(
                    "insert into node values (?, '000001', ?, '조문',?)",
                    (f"000001:{n}", str(n), str(n)),
                )
            db.execute(
                "insert into edge values ('000001:1','000001:2','인용','명시','제2조',null)"
            )
        self.dbs[0].execute(
            "insert into edge values ('000001:2','000001:3','예외','명시','제3조',null)"
        )
        self.dbs[1].execute(
            "insert into edge values ('000001:2','000001:4','인용','명시','제4조',null)"
        )
        self.dbs[1].execute(
            "insert into edge values ('000001:1','000001:5','정의 사용','추론','정의',null)"
        )

    def run_diff(self, **kwargs):
        return compare(self.dbs, self.days, self.inventory, "예시법", **kwargs)

    def test_movement_repeats_and_deleted_marker(self):
        old = {
            "1": ("제목", "이동"),
            "2": ("", "기존"),
            "3": ("", "가"),
            "5": ("", "반복"),
        }
        new = {
            "2": ("", "삭제 <2026.12.16>"),
            "3": ("", "나"),
            "4": ("제목", "이동"),
            "6": ("", "반복"),
            "7": ("", "반복"),
            "8": ("", "신규"),
        }
        changes = list(differences(old, new))
        self.assertIn(("moved", "1", "4", []), changes)
        self.assertIn(("deleted", "2", "2", []), changes)
        self.assertIn(("edited", "3", "3", []), changes)
        self.assertIn(("review", "5", None, ["6", "7"]), changes)
        self.assertIn(("added", None, "8", []), changes)

    def test_two_hops_and_dates(self):
        report = self.run_diff(number="제1조", depth=2)
        self.assertEqual(report["date_changes"], ["effective"])
        self.assertTrue(report["after"]["law"]["future"])
        self.assertFalse(report["before"]["law"]["future"])
        self.assertEqual(report["after"]["law"]["promulgated"], "20260601")
        self.assertEqual(report["counts"], {"link_removed": 1, "link_added": 1})
        lost, gained = report["changes"]
        self.assertEqual(lost["before"][1]["dst"], "000001:3")
        self.assertEqual(gained["after"][1]["dst"], "000001:4")
        self.assertIn("lsiSeq=10", lost["before"][0]["source"]["url"])
        self.assertIn("lsiSeq=11", gained["after"][0]["target"]["url"])
        self.assertEqual(self.run_diff(number="3", reverse=True, depth=2)["total"], 2)
        self.assertEqual(
            self.run_diff(number="1", inferred=True)["changes"][0]["after"][0][
                "evidence"
            ][0]["level"],
            "추론",
        )

    def test_classification_change_not_removed(self):
        self.dbs[1].execute("update edge set kind='예외' where dst='000001:2'")
        self.assertEqual(self.run_diff(number="1")["counts"], {"link_reclassified": 1})

    def test_missing_edition_and_new_law(self):
        with (
            patch("national.changes.catalog", return_value={}),
            self.assertRaises(ValueError),
        ):
            archived(None, "예시법", "2026-12-10", "2026-12-18")
        self.dbs[0].executescript("delete from node;delete from law;delete from edge;")
        report = self.run_diff(limit=2)
        self.assertIsNone(report["before"]["law"])
        self.assertEqual(report["counts"]["added"], 5)
        self.assertEqual(report["next_offset"], 2)
        self.assertEqual(self.run_diff(offset=2)["changes"][0]["after"]["number"], "3")

    def test_rollback_preserves_newer_snapshot(self):
        one, two = self.days
        result = remember(remember(one, two), one)
        self.assertEqual(result["history"], {two["as_of"]: two})
