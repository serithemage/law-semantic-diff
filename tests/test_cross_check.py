import unittest
from unittest.mock import patch

from experiments.cross_model.check import extract, live, render, reverse

SPEC = {"before": ["age", ">=", 25], "after": ["age", ">=", 18]}
SOURCE = "개정 전에는 25세 이상, 개정 후에는 18세 이상이다."


class ReverseTest(unittest.TestCase):
    def test_roundtrip(self):
        for age in range(121):
            for op in (">", ">="):
                spec = {**SPEC, "after": ["age", op, age]}
                self.assertEqual(extract(render(spec)), spec)

    def test_equivalent(self):
        alt = {**SPEC, "after": ["age", ">", 17]}
        self.assertEqual(reverse(SOURCE, alt)["source_check"], "match")

    def test_unknown(self):
        for text in [
            '제16조제2항 중 "25세"를 "18세"로 한다.',
            SOURCE + " 다만 예외가 있다.",
            "개정 후 18세 이상",
            "25세 이상이고 18세 이상",
        ]:
            self.assertEqual(reverse(text, SPEC)["source_check"], "review")

    def test_swapped(self):
        self.assertEqual(
            reverse('제16조제2항 중 "18세"를 "25세"로 한다.', SPEC)["conflicts"],
            ["before", "after"],
        )

    def test_shared_failure(self):
        with (
            patch(
                "experiments.cross_model.check.astra_generate.infer",
                return_value='{"before":["age",">=",25],"after":["age",">",18]}',
            ),
            patch(
                "experiments.cross_model.check.infer",
                return_value={
                    "raw": "definition prior equals age >= 25\ndefinition revised equals age > 18"
                },
            ),
        ):
            result, code = live(SOURCE)
            self.assertEqual(code, 1)
            self.assertEqual(result["witness"], {})
            for check in result["reverse"].values():
                self.assertEqual(check["conflicts"], ["after"])

    def test_no_reference_leak(self):
        with (
            patch(
                "experiments.cross_model.check.astra_generate.infer", return_value="{}"
            ) as astra,
            patch(
                "experiments.cross_model.check.infer", return_value={"error": "refusal"}
            ) as apple,
        ):
            self.assertEqual(live(SOURCE)[1], 2)
            astra.assert_called_once_with(SOURCE)
            self.assertEqual(apple.call_args.args[1], SOURCE)
        with self.assertRaises(ValueError):
            live(" ")
