import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from national.build import build
from national.edition import PINNED, describe, select
from national.refresh import activate, refresh, restore, stage
from national.sync import save


class Objects:
    def __init__(self):
        self.rows = {}

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.rows[Key]), "ETag": str(len(self.rows[Key]))}

    def upload_file(self, filename, bucket, key):
        self.rows[key] = Path(filename).read_bytes()

    def put_object(self, Bucket, Key, Body, **kwargs):
        if (
            Key == "current.json"
            and Key in self.rows
            and kwargs.get("IfMatch") != str(len(self.rows[Key]))
        ):
            raise ValueError("conflict")
        self.rows[Key] = Body if isinstance(Body, bytes) else Body.read()


def law(lid, name):
    return {
        "법령ID": lid,
        "법령명한글": name,
        "법령약칭명": "",
        "법령구분명": "법률",
        "법령일련번호": "1000",
        "시행일자": "20260101",
        "소관부처명": "예시",
    }


class RefreshTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "research.sqlite"
        self.store = Objects()
        # The upcoming list is covered in test_effective. Here it is unreachable.
        self.enterContext(
            patch("national.refresh.upcoming", side_effect=OSError("offline"))
        )
        self.enterContext(patch("builtins.print"))
        self.laws = {
            "000001": law("000001", "기본법"),
            "000002": law("000002", "다른법"),
        }
        (self.root / "list.json").write_text(json.dumps(self.laws))
        cache = self.root / "cache"
        cache.mkdir()
        for lid, row in self.laws.items():
            save(
                cache, lid, row, "eflaw", [["1", "제목", "「다른법」 제1조에 따른다."]]
            )
        with closing(sqlite3.connect(self.db)) as db:
            build(db, self.root)
        self.initial = stage(self.store, "test", self.db, self.laws, self.root)
        activate(self.store, "test", self.initial, None)
        self.work = self.root / "new"
        self.work.mkdir()

    def test_update_only_changed_and_restore(self):
        changed = {
            **self.laws,
            "000002": self.laws["000002"] | {"법령일련번호": "1001"},
        }
        with (
            patch("national.refresh.inventory", return_value=changed),
            patch(
                "national.sync.official", return_value=[["1", "제목", "변경"]]
            ) as fetch,
        ):
            result = refresh(self.store, "test", self.work)
        fetch.assert_called_once_with(changed["000002"])
        self.assertNotEqual(result["sha256"], self.initial["sha256"])
        with (
            patch.dict("os.environ", LAW_EDITION_BUCKET="test"),
            patch("national.edition.storage", return_value=self.store),
        ):
            path, meta = select(self.db, self.work)
            self.assertFalse(meta["stale"])
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(
                    db.execute("select body from node where id='000002:1'").fetchone()[
                        0
                    ],
                    "변경",
                )
                self.assertTrue(
                    db.execute(
                        "select 1 from edge where src='000001:1' and dst='000002:1'"
                    ).fetchone()
                )
            restore(self.store, "test", self.initial, self.work / "rollback.sqlite")
            self.assertEqual(
                self.db.read_bytes(), (self.work / "rollback.sqlite").read_bytes()
            )
            activate(
                self.store,
                "test",
                self.initial,
                str(len(self.store.rows["current.json"])),
            )
            self.assertEqual(select(self.db, self.work)[0], self.db)

    def test_reviewed_retirement_drops_the_law_from_the_next_edition(self):
        with (
            patch(
                "national.refresh.inventory",
                return_value={"000001": self.laws["000001"]},
            ),
            patch.dict("national.refresh.RETIRED", {"000002": "유효기간 만료"}),
        ):
            updated = refresh(self.store, "test", self.work)
        self.assertNotEqual(updated["version"], self.initial["version"])
        path = self.root / "retired.sqlite"
        restore(self.store, "test", updated, path)
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute("select id from law").fetchall(), [("000001",)])

    def test_missing_and_corrupt_do_not_publish(self):
        before = self.store.rows["current.json"]
        with (
            patch(
                "national.refresh.inventory",
                return_value={"000001": self.laws["000001"]},
            ),
            self.assertRaisesRegex(ValueError, "missing laws"),
        ):
            refresh(self.store, "test", self.work)
        self.store.rows[f"editions/{self.initial['sha256']}.sqlite.gz"] = b"corrupt"
        with (
            patch(
                "national.refresh.inventory",
                return_value=self.laws | {"000003": law("000003", "추가법")},
            ),
            self.assertRaises(OSError),
        ):
            refresh(self.store, "test", self.work)
        self.assertEqual(self.store.rows["current.json"], before)

    def test_no_change_and_staleness(self):
        before = self.store.rows.copy()
        with patch("national.refresh.inventory", return_value=self.laws):
            result = refresh(self.store, "test", self.work)
        self.assertEqual(before.keys(), self.store.rows.keys())
        self.assertEqual(self.initial["sha256"], result["sha256"])
        now = datetime.fromisoformat(result["checked_at"]).astimezone(UTC)
        self.assertFalse(describe(result, now + timedelta(hours=47))["stale"])
        self.assertTrue(describe(result, now + timedelta(hours=48))["stale"])
        self.assertTrue(describe(PINNED)["stale"])
