import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from national.build import SCHEMA
from national.portable import pack, restore
from national.query import lookup, trace
from national.relations import edges, index_names
from national.sync import markdown


class NationalTests(unittest.TestCase):
    def test_citation_scope(self):
        laws = {
            "000001": {"법령명한글": "기본법", "법령약칭명": ""},
            "000002": {"법령명한글": "다른 법", "법령약칭명": ""},
        }
        rows = [
            ("1", "정의", '"선거인"이란 유권자를 말한다.'),
            (
                "2",
                "요건",
                "선거인명부. 「다른 법」 제2조의3제1항 및 제4조에 따른다. 제5조를 준용한다.",
            ),
            ("3", "범위", "선거인은 제999조에 따른다."),
        ]
        links = list(
            edges(
                laws,
                rows,
                "000001",
                index_names(laws),
                {"000002:2의3", "000002:4", "000001:5"},
            )
        )
        self.assertEqual(
            [dst for _, dst, *_ in links],
            ["000002:2의3", "000002:4", "000001:5", None, "000001:1"],
        )
        self.assertEqual(links[2][2], "준용")
        self.assertEqual(links[-1][-1], "선거인")

    def test_decree(self):
        laws = {
            "000001": {"법령명한글": "기본법", "법령약칭명": ""},
            "000002": {"법령명한글": "기본법 시행령", "법령약칭명": ""},
        }
        links = list(
            edges(
                laws,
                [("4", "범위", "법 제3조에 따른다.")],
                "000002",
                index_names(laws),
                {"000001:3"},
            )
        )
        self.assertEqual(links[0][1], "000001:3")

    def test_markdown(self):
        self.assertEqual(
            markdown(
                "---\nx\n---\n##### 제4조의2 (대상)\n\n**①** 설명\n## 부칙\n##### 제1조\n예외"
            ),
            [["4의2", "대상", "① 설명"]],
        )

    def test_query_and_restore(self):
        with (
            closing(sqlite3.connect(":memory:")) as db,
            tempfile.TemporaryDirectory() as path,
        ):
            db.executescript(SCHEMA)
            db.execute(
                "insert into law values('123456','예시 법','법률','1','20200101','부처','git')"
            )
            for i in range(1, 4):
                db.execute(
                    "insert into node values(?,?,?,?,?)",
                    (f"123456:{i}", "123456", str(i), "제목", "내용"),
                )
            for a, b, level in [(1, 2, "명시"), (2, 1, "명시"), (3, 2, "추론")]:
                db.execute(
                    "insert into edge values(?,?,?,?,?,?)",
                    (f"123456:{a}", f"123456:{b}", "인용", level, "문구", None),
                )
            pack(db, Path(path))
            with closing(sqlite3.connect(":memory:")) as copy:
                restore(copy, Path(path))
                key = lookup(copy, "예시법", "제2조")
                self.assertEqual(len(trace(copy, key, True, 5)["paths"]), 1)
                self.assertTrue(trace(copy, key, True, 5, True, 1)["truncated"])
                self.assertEqual(len(trace(copy, key, True, 5, True)["paths"]), 2)
