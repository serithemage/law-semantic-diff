import json
import subprocess
import sys
import unittest
from itertools import product
from pathlib import Path

from lawdiff import compare, unique_keys

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/benefit.json"


class DiffTest(unittest.TestCase):
    def test_benefit(self):
        result = compare(json.loads(EXAMPLE.read_text()))
        for key, expected in [("gained", (False, True)), ("lost", (True, False))]:
            age, income = (result[key][k] for k in ("age", "income"))
            self.assertEqual(
                (age >= 65 and income < 50000000, age >= 63 and income < 45000000),
                expected,
            )

    def test_exhaustive(self):
        # Independent truth sets for every pair of rules on 25 possible inputs.
        rules = [
            (["x", ">=", 2], lambda x, y: x >= 2),
            ({"not": ["x", "<=", 1]}, lambda x, y: x > 1),
            ({"all": [["x", ">", 1], ["y", "<", 3]]}, lambda x, y: x >= 2 and y <= 2),
            ({"any": [["x", "==", 4], ["y", "!=", 0]]}, lambda x, y: x == 4 or y != 0),
            (["y", "<", 0], lambda x, y: False),
            (["x", "<=", 4], lambda x, y: True),
        ]
        for (a, f), (b, g) in product(rules, repeat=2):
            result = compare(
                {"domain": {"x": [0, 4], "y": [0, 4]}, "before": a, "after": b}
            )
            old, new = [
                {p for p in product(range(5), repeat=2) if fn(*p)} for fn in (f, g)
            ]
            self.assertEqual(result["equivalent"], old == new)
            for key, points in [("gained", new - old), ("lost", old - new)]:
                w = result[key]
                if points:
                    self.assertIn((w["x"], w["y"]), points)
                else:
                    self.assertIsNone(w)

    def test_invalid(self):
        for rule in (
            ["age", ">", True],
            ["missing", "==", 0],
            {"any": []},
            {"not": None},
        ):
            with self.assertRaises(ValueError):
                compare({**json.loads(EXAMPLE.read_text()), "after": rule})
        with self.assertRaises(ValueError):
            compare({**json.loads(EXAMPLE.read_text()), "domain": {"age": [1, 0]}})
        with self.assertRaises(ValueError):
            json.loads('{"age":1,"age":2}', object_pairs_hook=unique_keys)

    def test_gate(self):
        run = subprocess.run(
            [sys.executable, "-m", "lawdiff", str(EXAMPLE), "--fail-on", "lost"],
            check=False,
            capture_output=True,
        )
        self.assertEqual(run.returncode, 1)
        self.assertIsNotNone(json.loads(run.stdout)["lost"])
