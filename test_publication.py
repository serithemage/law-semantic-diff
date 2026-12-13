import csv
import json
import tempfile
import unittest
from pathlib import Path

from publication.build import build, render


class PublicationTests(unittest.TestCase):
    def test_static_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            graph = path / "graph.html"
            graph.write_text("<p>map</p>")
            site = path / "site"
            build(site, graph)
            self.assertEqual(
                {p.name for p in site.iterdir()},
                {"index.html", "map.html", "results.csv", "results.json"},
            )
            self.assertEqual((site / "map.html").read_text(), graph.read_text())
            with (site / "results.csv").open(encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 33)
            self.assertEqual((site / "index.html").read_text().count("<details "), 33)
            self.assertEqual(
                [row["article"] for row in rows],
                [
                    row["article"]
                    for row in json.loads((site / "results.json").read_text())
                ],
            )
            self.assertFalse(any(r["article"] == "공직선거법 제15조" for r in rows))
            self.assertEqual(sum(bool(r["review"]) for r in rows), 2)
            self.assertEqual(sum(bool(r["witness"]) for r in rows), 6)
            self.assertFalse(
                any(
                    v.startswith(("=", "+", "-", "@"))
                    for row in rows
                    for v in row.values()
                )
            )
            self.assertNotIn("<script>", render({**rows[0], "reason": "<script>"}))
