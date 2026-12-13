import json
import unittest
from pathlib import Path

from lawdiff import compare


def load(name):
    return json.loads(
        (Path(__file__).resolve().parents[1] / "examples" / name).read_text()
    )


def fixed(spec, **values):
    domain = dict(spec["domain"])
    for k, v in values.items():
        assert k in domain and domain[k][0] <= v <= domain[k][1]
        domain[k] = [v, v]
    return compare({**spec, "domain": domain})


class RuleTest(unittest.TestCase):
    def test_bad_reference(self):
        spec = load("transition.json")
        for target in ["missing", "a"]:
            spec["rules"].update(a={"ref": "b"}, b={"ref": target})
            with self.assertRaises(ValueError):
                compare(spec)

    def test_transition(self):
        spec = load("transition.json")
        self.assertIsNone(compare(spec)["gained"])
        for existing, start in [(0, 0), (1, 90)]:
            for day in [-1, 0, 89, 90]:
                result = fixed(spec, existing=existing, day=day, income=45000000)
                self.assertEqual(result["lost"] is not None, day >= start)

    def test_local(self):
        spec = load("election/local_2022.json")
        self.assertIsNone(compare(spec)["lost"])
        for inputs in [
            {"days_from_effect": -1},
            {"citizen": 0},
            {"age": 25},
            {"special_return": 0, "registration_days": 59},
            {"special_return": 1, "registered_since_roll": 0},
        ]:
            self.assertTrue(fixed(spec, **inputs)["equivalent"])
        for special, days in [(0, 60), (1, 40)]:
            result = fixed(
                spec,
                special_return=special,
                registration_days=days,
                registered_since_roll=1,
                days_from_effect=0,
                age=18,
            )
            self.assertIsNotNone(result["gained"])
