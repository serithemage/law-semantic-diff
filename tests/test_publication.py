import csv
import json
import re
import struct
import tempfile
import unittest
from html import escape
from pathlib import Path

from publication.build import build, render, voting_examples


class PublicationTests(unittest.TestCase):
    def test_client_prompts(self):
        root = Path(__file__).resolve().parents[1]
        guide = (root / "docs/clients.md").read_text()
        readme = (root / "README.md").read_text()
        prompts = re.findall(
            r"<!-- prompt:(\w+) -->\n```text\n(.*?)\n```", guide, re.DOTALL
        )
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp) / "site"
            build(site, root / "national/explorer.html")
            page = (site / "index.html").read_text()
        self.assertEqual(len(prompts), 5)
        for key, prompt in prompts:
            self.assertIn(prompt, readme)
            self.assertIn(f'data-copy="text-{key}"', page)
            self.assertIn(f'id="text-{key}">{escape(prompt)}</p>', page)
        for page_text in (readme, page):
            self.assertIn(
                "기능 제안, 버그 리포트, 문서 개선과 코드 기여를 환영합니다", page_text
            )
            self.assertIn("issues/new/choose", page_text)

    def test_voting_examples(self):
        self.assertEqual(
            voting_examples(),
            {
                "16-0": [False, False],
                "16-1": [False, False],
                "17-0": [False, False],
                "17-1": [False, True],
                "18-0": [False, False],
                "18-1": [True, True],
            },
        )

    def test_static_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            graph = path / "graph.html"
            graph.write_text(
                (
                    Path(__file__).resolve().parents[1] / "national/explorer.html"
                ).read_text()
            )
            site = path / "site"
            build(site, graph)
            self.assertEqual(
                {p.name for p in site.iterdir()},
                {
                    "index.html",
                    "map.html",
                    "results.csv",
                    "results.json",
                    "share-report.png",
                    "share-map.png",
                },
            )
            self.assertEqual((site / "map.html").read_text(), graph.read_text())
            report = (site / "index.html").read_text()
            self.assertIn('href="#principle"', report)
            self.assertLess(
                report.index('id="purpose"'), report.index('id="principle"')
            )
            self.assertLess(
                report.index('id="principle"'), report.index('id="results"')
            )
            self.assertIn("const votes=" + json.dumps(voting_examples()) + ";", report)
            self.assertIn('href="#clients"', report)
            self.assertIn('id="clients"', report)
            self.assertIn('href="#audience"', report)
            self.assertIn('id="audience"', report)
            self.assertEqual(report.count("<dt>"), 8)
            readme = (Path(__file__).resolve().parents[1] / "README.md").read_text()
            self.assertIn("## 누구에게 유용할까?", readme)
            self.assertIn('href="#limitations"', report)
            self.assertIn('id="limitations"', report)
            for text in (readme, report):
                for phrase in (
                    "프로젝트의 근본적인 한계",
                    "법률 해석과 사실인정",
                    "경과조치",
                    "법률 자문을 대신할 수 없",
                ):
                    self.assertIn(phrase, text)
            for role in report.split("<dt>")[1:]:
                self.assertIn(role.split("</dt>")[0], readme)
            base = "https://serithemage.github.io/law-semantic-diff/"
            for page, slug, image in [
                ("index.html", "", "share-report.png"),
                ("map.html", "map.html", "share-map.png"),
            ]:
                head = (site / page).read_text().split("</head>")[0]
                self.assertIn(f'property="og:url" content="{base}{slug}"', head)
                self.assertIn(f'property="og:image" content="{base}{image}"', head)
                self.assertIn(f'name="twitter:image" content="{base}{image}"', head)
                self.assertIn('name="twitter:card" content="summary_large_image"', head)
                data = (site / image).read_bytes()
                self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertEqual(struct.unpack(">II", data[16:24]), (1200, 630))
            with (site / "results.csv").open(encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 33)
            preview = report.split('id="evidence" tabindex="0">')[1].split("</pre>")[0]
            fields = ("article", "status", "review", "path", "reason")
            self.assertEqual(
                preview.splitlines()[1:],
                [escape(" | ".join(row[key] for key in fields)) for row in rows],
            )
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
