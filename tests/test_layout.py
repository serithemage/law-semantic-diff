"""Protect CLI entry points and published repository links during file moves."""

import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class LayoutTest(unittest.TestCase):
    def test_legacy_and_module_entrypoints(self):
        def output(*args):
            return subprocess.check_output(
                [sys.executable, *args, "examples/benefit.json"], cwd=ROOT
            )

        self.assertEqual(output("lawdiff.py"), output("-m", "lawdiff"))

    def test_repository_links(self):
        docs = list(ROOT.glob("*.md"))
        for directory in (
            "experiments",
            "examples",
            "national",
            "impact",
            "publication",
            "docs",
            "harness",
        ):
            docs.extend((ROOT / directory).rglob("*.md"))
        for doc in docs:
            for target in re.findall(r"\]\(([^)]+)\)", doc.read_text()):
                if not target.startswith(("https:", "http:", "#", "mailto:")):
                    with self.subTest(page=doc.name, link=target):
                        self.assertTrue((doc.parent / target.split("#")[0]).exists())

    def test_pages_repository_targets(self):
        text = (ROOT / "publication/index.html").read_text()
        links = re.findall(r'law-semantic-diff/(?:tree|blob)/main/([^"]+)', text)
        self.assertTrue(links)
        for link in links:
            self.assertTrue((ROOT / link.split("#")[0]).exists(), link)
