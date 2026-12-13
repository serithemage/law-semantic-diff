import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.compound.check import REFERENCES, ROOT, analyze, candidate
from experiments.compound.mutations import measure
from lawdiff import verify_versions
from lawdiff.io import read


def generated(name):
    return candidate(ROOT / "inputs" / f"{name}.json", ROOT / "runs" / f"{name}.json")


class CompoundTests(unittest.TestCase):
    def test_all_generated(self):
        for name, path in REFERENCES.items():
            with self.subTest(name=name):
                self.assertEqual(
                    analyze(read(path), generated(name))["status"], "equivalent"
                )

    def test_rule_names_are_local(self):
        spec = {
            "domain": {"x": [0, 3]},
            "rules": {"r": ["x", ">=", 2]},
            "before": {"ref": "r"},
            "after": {"ref": "r"},
        }
        other = {**spec, "rules": {"r": ["x", ">", 2]}}
        verdict = verify_versions(spec, other)
        for side in ("before", "after"):
            self.assertEqual(verdict[side]["lost"], {"x": 2})

    def test_no_domain_shrink(self):
        spec = generated("transition")
        with self.assertRaisesRegex(ValueError, "domain"):
            verify_versions(
                spec, {**spec, "domain": {**spec["domain"], "day": [0, 89]}}
            )

    def test_protection_extra_day(self):
        spec = generated("transition")
        spec["after"] = {
            "base": spec["after"],
            "unless": {"all": [["existing", "==", 1], ["day", "==", 90]]},
            "then": spec["before"],
        }
        errors = analyze(read(REFERENCES["transition"]), spec)["errors"]
        self.assertNotIn("before", errors)
        point = errors["after"]["candidate_only"]
        self.assertEqual((point["existing"], point["day"]), (1, 90))
        self.assertTrue(45000000 <= point["income"] < 50000000)

    def test_omit_fraud_exclusion(self):
        spec = generated("grant")
        spec["after"] = {
            "any": [spec["after"], {"all": [["waiver", "==", 1], ["points", ">", 60]]}]
        }
        point = analyze(read(REFERENCES["grant"]), spec)["errors"]["after"][
            "candidate_only"
        ]
        self.assertEqual((point["waiver"], point["fraud"]), (1, 1))
        self.assertGreater(point["points"], 60)

    def test_boundaries(self):
        for name, total in {
            "benefit": 4,
            "candidacy": 3,
            "grant": 3,
            "local": 4,
            "transition": 5,
        }.items():
            with self.subTest(name=name):
                self.assertEqual(measure(generated(name)), (total, 0))

    def test_stale(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "changed.json"
            source.write_text("{}")
            with self.assertRaisesRegex(ValueError, "stale"):
                candidate(source, ROOT / "runs/benefit.json")
