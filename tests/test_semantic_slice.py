import unittest

from experiments.slicing.check import ROOT, local, party
from experiments.slicing.sources import REVISIONS
from lawdiff.io import read
from lawdiff.slicing import analyze

REF = {"ref": "r"}
DOMAIN = {"x": [0, 10]}
RULES = {"r": ["x", ">=", 4]}


class SliceTests(unittest.TestCase):
    def test_pinned_articles(self):
        sources = read(ROOT / "sources.json")
        self.assertEqual(sources.keys(), REVISIONS.keys())
        for key, (law, article, commit) in REVISIONS.items():
            row = sources[key]
            self.assertIn(commit, row["url"])
            self.assertEqual((row["law"], row["article"]), (law, article))
            self.assertRegex(row["sha256"], r"^[a-f0-9]{64}$")

    def test_cross_law(self):
        results = party()
        self.assertEqual(
            results["party_old"]["influential"]["vote"]["path"], ["party_old", "vote"]
        )
        for key in ["vote", "party_old"]:
            self.assertEqual(
                results[key]["amendment"]["gained"], {"age": 18, "citizen": 1}
            )
            self.assertIsNone(results[key]["amendment"]["lost"])
        self.assertIn("vote", results["party_new"]["unreachable"])
        self.assertTrue(results["party_new"]["amendment"]["equivalent"])

    def test_effective_date(self):
        results = local()
        self.assertEqual(results["before_effect"]["masked"], ["new_age_requirement"])
        self.assertTrue(results["before_effect"]["amendment"]["equivalent"])
        self.assertEqual(results["from_effect"]["masked"], ["old_age_requirement"])
        self.assertIn(
            results["from_effect"]["amendment"]["gained"]["age"], range(18, 25)
        )
        self.assertIsNone(results["all_dates"]["amendment"]["lost"])

    def test_shared_rule_and_dead_branch(self):
        results = analyze(
            DOMAIN,
            RULES,
            {
                "tautology": {"any": [REF, {"not": REF}]},
                "dead": {"all": [REF, ["x", ">", 10]]},
            },
        )
        for row in results.values():
            self.assertEqual(row["masked"], ["r"])

    def test_negative(self):
        result = analyze(DOMAIN, RULES, {"t": {"not": REF}}, {"r": ["x", ">=", 5]})["t"]
        self.assertIsNone(result["influential"]["r"]["positive"])
        self.assertIsNotNone(result["influential"]["r"]["negative"])
        self.assertEqual(result["amendment"]["gained"], {"x": 4})

    def test_potential_not_actual(self):
        result = analyze(
            DOMAIN, RULES, {"t": {"all": [REF, ["x", ">=", 8]]}}, {"r": ["x", ">=", 5]}
        )["t"]
        self.assertIn("r", result["influential"])
        self.assertTrue(result["amendment"]["equivalent"])

    def test_invalid(self):
        for changes in ({"unknown": REF}, {"r": REF}):
            with self.assertRaises(ValueError):
                analyze(DOMAIN, RULES, {"t": REF}, changes)
