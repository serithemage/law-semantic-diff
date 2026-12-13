import unittest
from unittest.mock import patch

from experiments.dual.check import evaluate, native, parse

JSON = '{"before":["age",">=",20],"after":["age",">=",19]}'
CODE = "definition prior equals age >= 20\ndefinition revised equals age >= 19"


def score(code, old=20, new=19):
    return evaluate({"json": {"raw": JSON}, "catala": {"raw": code}}, old, new)


class DualTests(unittest.TestCase):
    def test_equal_not_identical(self):
        self.assertEqual(score(CODE.replace(">= 19", "> 18"))["status"], "correct")

    def test_exclusive(self):
        result = score(CODE.replace(">= 19", "> 19"))
        self.assertEqual(result["status"], "disagree")
        self.assertEqual(result["witness"], {"after": {"left_only": 19}})

    def test_shared_error(self):
        result = score(CODE, 19, 18)
        self.assertEqual(result["status"], "shared_error")
        self.assertEqual(result["json"], result["catala"])
        self.assertEqual(result["json"]["after"], {"right_only": 18})

    def test_reject_untrusted_text(self):
        for text in [CODE + "\nextra", "def prior(age): return True", None]:
            self.assertEqual(score(text)["status"], "invalid")
        for text in [
            JSON.replace("20", "true"),
            JSON.replace("20", "121"),
            JSON.replace('{"before"', '{"before":1,"before"'),
        ]:
            with self.assertRaises(ValueError):
                parse("json", text)

    def test_interpreter_checks_all_points(self):
        decisions = {
            f"case_{age}_{field}": str(age >= n).lower()
            for age in range(121)
            for field, n in [("prior", 20), ("revised", 19)]
        }
        spec, text = parse("catala", CODE)
        with patch("experiments.dual.check.execute", return_value=decisions):
            native(text, spec)
            decisions["case_120_revised"] = "false"
            with self.assertRaisesRegex(ValueError, "120"):
                native(text, spec)

    def test_independent_requests(self):
        from experiments.dual.generate import SCRIPT, STRUCTURED
        from experiments.dual.live import check

        with patch(
            "experiments.dual.live.infer", side_effect=[{"raw": JSON}, {"raw": CODE}]
        ) as model:
            report, code = check("source", "structured", False)
            self.assertEqual(report["status"], "equivalent")
            self.assertEqual(code, 0)
            self.assertEqual(
                [c.args for c in model.call_args_list],
                [
                    ("live", "source", "json", SCRIPT),
                    ("live", "source", "catala", STRUCTURED),
                ],
            )
