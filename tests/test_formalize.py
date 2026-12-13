import unittest

from experiments.benchmark.formalize import draft, verify


class ExtractionTest(unittest.TestCase):
    def test_invalid(self):
        for raw in [
            "{}",
            '{"before":true,"after":18}',
            '{"before":19,"after":121}',
            '{"before":19,"after":18,"after":20}',
            "arbitrary text",
        ]:
            with self.assertRaises(ValueError):
                draft(raw)

    def test_wrong_threshold(self):
        correct = draft('{"before":19,"after":18}')
        for raw, side in [
            ('{"before":20,"after":18}', "before"),
            ('{"before":19,"after":19}', "after"),
        ]:
            with self.assertRaisesRegex(ValueError, side + " mismatch"):
                verify(draft(raw), correct)

    def test_same_change_wrong_rules(self):
        with self.assertRaisesRegex(ValueError, "before mismatch"):
            verify(draft('{"before":20,"after":20}'), draft('{"before":19,"after":19}'))
