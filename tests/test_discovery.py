import unittest

from experiments.discovery.benchmark import align, benchmark
from experiments.discovery.check import load, validate
from experiments.discovery.generate import ROOT


def fixture(name):
    path = ROOT / "texts" / f"{name}.txt"
    doc, _ = load(path, ROOT / "runs" / f"{name}.json")
    return path.read_text(), doc


class DiscoveryTest(unittest.TestCase):
    def test_age_change(self):
        result = benchmark("assembly")
        self.assertEqual(result["status"], "equivalent")
        self.assertIsNone(result["amendment"]["lost"])
        self.assertIn(result["amendment"]["gained"]["age"], range(18, 25))

    def test_residency_gap(self):
        result = benchmark("local")
        self.assertEqual(result["resident_only"], "equivalent")
        for side in ("before", "after"):
            self.assertEqual(result["errors"][side]["reference_only"]["is_resident"], 0)
            self.assertIsNone(result["errors"][side]["candidate_only"])
        _, doc = fixture("local")
        self.assertTrue(
            any(
                "제28조" in ref["target"] and ref["status"] == "external"
                for ref in doc["references"]
            )
        )

    def test_equivalent_wording(self):
        result = benchmark("marriage")
        self.assertEqual(result["status"], "equivalent")
        self.assertTrue(result["amendment"]["equivalent"])

    def test_incomplete(self):
        self.assertEqual(benchmark("missing")["status"], "abstained")
        source, doc = fixture("missing")
        doc["unresolved"] = []
        with self.assertRaisesRegex(ValueError, "reason"):
            validate(source, doc)

    def test_evidence(self):
        for key in ["fields", "references"]:
            source, doc = fixture("local")
            row = doc[key][0] if key == "references" else doc[key]["age_years"]
            row["quote"] = "제99999조"
            with self.assertRaisesRegex(ValueError, "evidence"):
                validate(source, doc)

    def test_boolean(self):
        source, doc = fixture("assembly")
        doc["spec"]["domain"]["is_national"] = [0, 2]
        with self.assertRaisesRegex(ValueError, "boolean"):
            validate(source, doc)

    def test_coverage(self):
        with self.assertRaisesRegex(ValueError, "omits"):
            align(
                {"domain": {"age": [0, 120]}},
                {"domain": {"years": [18, 120]}},
                {"age": "years"},
            )
