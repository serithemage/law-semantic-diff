import json
import unittest

from experiments.election import ROOT, check, replay


class ElectionTest(unittest.TestCase):
    def test_historical_changes(self):
        self.assertEqual(check(), [])

    def test_wrong_boundary(self):
        spec = json.loads((ROOT / "vote_2020.json").read_text())
        spec["after"] = ["age", ">", 18]
        self.assertEqual(replay(spec, None), {"gained": [], "lost": []})
