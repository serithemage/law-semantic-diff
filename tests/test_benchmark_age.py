import unittest
from unittest.mock import patch

from experiments.benchmark.age import (
    MODEL,
    assess,
    check_solver,
    digest,
    mutations,
    reference,
    run,
    witness_counts,
)


class BenchmarkTest(unittest.TestCase):
    def test_score(self):
        gold = reference(16, 18)
        self.assertEqual(assess(gold, '{"before":16,"after":18}'), ("correct", {}))
        self.assertEqual(assess(gold, "{}"), ("invalid", {}))
        self.assertEqual(
            assess(gold, '{"before":16,"after":19}'), ("wrong", {"after": {"age": 18}})
        )

    def test_end_to_end(self):
        for raw, counts in [
            ('{"before":25,"after":18}', (1, 1, 1)),
            ('{"before":18,"after":25}', (0, 1, 1)),
            ("{}", (0, 1, 0)),
        ]:
            self.assertEqual(witness_counts(25, 18, raw), counts)
        self.assertEqual(witness_counts(18, 18, '{"before":18,"after":18}'), (0, 0, 0))

    def test_directions(self):
        for old, new in [(18, 16), (16, 18), (18, 18)]:
            check_solver(old, new)
            self.assertEqual(mutations(old, new), 4)

    def test_bad_witness(self):
        with (
            patch(
                "experiments.benchmark.age.compare",
                return_value={"lost": {"age": 18}, "gained": None},
            ),
            self.assertRaises(ValueError),
        ):
            check_solver(16, 18)

    def test_no_gold_in_prompt(self):
        cases = [["case", "law", 20, 19, "first", "second"]]
        record = {"extractor": digest(MODEL.read_bytes()), "responses": {}}
        with patch("experiments.benchmark.age.infer", return_value="{}") as model:
            statuses, count = run(cases, record, live=True)
            self.assertEqual(
                [c.args for c in model.call_args_list], [("first",), ("second",)]
            )
            self.assertEqual(
                (list(statuses.values()), count), (["invalid", "invalid"], 4)
            )
        cases[0][4] = "changed"
        with self.assertRaisesRegex(ValueError, "source changed"):
            run(cases, record)
