import json
import unittest
from unittest.mock import patch

from experiments.catala import check as cross


class CrossCheckTest(unittest.TestCase):
    def test_transition_boundary(self):
        spec = json.loads((cross.ROOT / "examples/transition.json").read_text())
        point = {"existing": 1, "income": 45000000, "day": 89}
        self.assertEqual(list(cross.expected(spec, point)), [True, True])
        point["day"] = 90
        self.assertEqual(list(cross.expected(spec, point)), [True, False])
        self.assertIn("-- elapsed_days: (90)", cross.harness("Transition", [point]))

    def test_same_delta_wrong_decisions(self):
        grid = {"existing": [1], "income": [45000000], "day": [89]}
        with (
            patch.object(cross, "CASES", {"Transition": ("transition.json", grid)}),
            patch.object(
                cross,
                "execute",
                return_value={"case_0_prior": "false", "case_0_revised": "false"},
            ),
            self.assertRaisesRegex(SystemExit, "prior"),
        ):
            cross.main()

    def test_missing_result(self):
        with (
            patch.object(cross, "execute", return_value={}),
            self.assertRaisesRegex(SystemExit, "Catala=None"),
        ):
            cross.main()
