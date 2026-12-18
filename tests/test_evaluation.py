"""Every statute, amendment, reviewer and expectation here is hypothetical."""

import json
import sqlite3
import unittest
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from harness import evaluation
from harness.checks import run
from harness.intake import HERE, REPO, authorize, draft, source_hash
from lawdiff.io import read
from national.build import SCHEMA

RECORDED = datetime(2026, 12, 1, tzinfo=UTC)
ATTACHED = datetime(2026, 12, 19, tzinfo=UTC)
EDGES = [
    ("900002:3", "900001:2", "명시", (0, 1)),
    ("900002:4", "900001:2", "명시", (1,)),
    ("900002:6", "900001:2", "추론", (0, 1)),
    ("900002:7", "900002:3", "명시", (0, 1)),
]


def editions():
    dbs = [sqlite3.connect(":memory:") for _ in range(2)]
    for i, db in enumerate(dbs):
        db.executescript(SCHEMA)
        for lid, name, numbers in [
            ("900001", "가상소득법", (1, 2)),
            ("900002", "가상지원법", range(3, 8)),
        ]:
            db.execute(
                "insert into law values (?,?,'법률',?,?,'','eflaw')",
                (lid, name, lid + str(i), ["20260101", "20261215"][i]),
            )
            for n in numbers:
                body = f"가상 조문 {n}" + ("" if n != 2 else f" 기준 {i}")
                db.execute(
                    "insert into node values (?,?,?,'가상',?)",
                    (f"{lid}:{n}", lid, str(n), body),
                )
        for src, dst, level, sides in EDGES:
            if i in sides:
                db.execute(
                    "insert into edge values (?,?,'인용',?,'가상 인용',null)",
                    (src, dst, level),
                )
    return dbs


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.approved = self.folder / "approved"
        self.approved.mkdir()
        patcher = patch.object(evaluation, "CASES", self.folder)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.dbs = editions()
        for db in self.dbs:
            self.addCleanup(db.close)
        self.draft = read(HERE / "cases" / "example.json")

    def prepare(self, **changes):
        path = evaluation.register(self.draft | changes, now=RECORDED)
        case = read(path)
        evaluation.attach(case, evaluation.detect(case, self.dbs), now=ATTACHED)
        return path, case

    def score(self, split="development"):
        return evaluation.score(split, approved=self.approved)


class EvaluationTests(Fixture):
    def test_scores_inside_recorded_scope(self):
        _, case = self.prepare()
        report = self.score()
        metrics = report["metrics"]
        self.assertEqual(
            [metrics[k]["value"] for k in ("precision", "recall")], [0.5, 0.5]
        )
        self.assertEqual(metrics["candidate_hold_rate"]["numerator"], 1)
        self.assertEqual(metrics["candidate_hold_rate"]["denominator"], 3)
        self.assertEqual(metrics["condition_error_rate"]["value"], 0.0)
        self.assertEqual(metrics["condition_hold_rate"]["value"], 0.0)
        self.assertIsNone(metrics["reviewer_disagreement"]["value"])
        self.assertFalse(report["by_domain"]["선거"]["precision"]["computable"])
        self.assertEqual(
            report["sample"],
            {
                "cases": 1,
                "pending": [],
                "hypothetical": 1,
                "real_by_domain": {"선거": 0, "복지": 0},
                "articles": 4,
                "decision_points": 2,
            },
        )
        self.assertFalse(report["completion"]["met"])
        row = report["cases"][0]
        self.assertEqual(
            [(f["finding"], f["article"]) for f in row["findings"]],
            [("missed", "900002:5"), ("wrong_link", "900002:4")],
        )
        self.assertEqual(row["outside_scope"], ["900002:7"])
        self.assertEqual(row["held"], ["900002:6"])
        self.assertEqual(row["notes"], [])
        self.assertFalse(row["differing_inputs"]["equivalent"])
        self.assertIsNone(row["differing_inputs"]["gained"])
        self.assertLess(row["differing_inputs"]["lost"]["income"], 50000000)
        for key in ("exceptions", "transitional", "assumptions"):
            self.assertEqual(row[key], case["context"][key])
        output = read(self.folder / "results" / f"{case['id']}.json")["output"]
        added = output["candidates"]["900002:4"]
        self.assertEqual(added["editions"], ["after"])
        self.assertIn("lsiSeq=9000021", added["source"]["url"])
        self.assertEqual(output["diff"]["2"]["counts"]["edited"], 1)
        self.assertEqual(self.score("evaluation")["sample"]["cases"], 0)

    def test_empty_denominators_are_not_computable(self):
        review = {
            "reviewer": "hypothetical-reviewer-1",
            "scope": ["900002:5"],
            "affected": [],
            "held": [],
            "decisions": [],
        }
        draft_ = {k: v for k, v in self.draft.items() if k != "spec"}
        path = evaluation.register(draft_ | {"expectations": [review]}, now=RECORDED)
        self.assertEqual(self.score()["sample"]["pending"], [path.stem])
        case = read(path)
        evaluation.attach(case, evaluation.detect(case, self.dbs), now=ATTACHED)
        for name, metric in self.score()["metrics"].items():
            with self.subTest(metric=name):
                self.assertIsNone(metric["value"])
                self.assertEqual(metric["denominator"], 0)
                self.assertFalse(metric["computable"])

    def test_missing_formula_is_a_hold(self):
        draft_ = {k: v for k, v in self.draft.items() if k != "spec"}
        self.draft = draft_
        self.prepare()
        metrics = self.score()["metrics"]
        self.assertEqual(metrics["condition_hold_rate"]["value"], 1.0)
        self.assertFalse(metrics["condition_error_rate"]["computable"])

    def test_expectation_cannot_change_after_results(self):
        path, case = self.prepare()
        with self.assertRaises(FileExistsError):
            evaluation.attach(case, {}, now=ATTACHED)
        with self.assertRaisesRegex(ValueError, "results exist"):
            evaluation.register(self.draft, now=RECORDED)
        edited = deepcopy(case)
        edited["expectations"][0]["affected"] = ["900002:3"]
        path.write_text(json.dumps(edited))
        with self.assertRaisesRegex(ValueError, "expectation changed"):
            self.score()
        edited["expectations"][0]["sha256"] = evaluation.seal(
            edited, edited["expectations"][0]
        )
        path.write_text(json.dumps(edited))
        with self.assertRaisesRegex(ValueError, "after results were attached"):
            self.score()
        path.write_text(json.dumps(case))
        results = self.folder / "results" / path.name
        stored = read(results)
        stored["output"]["candidates"].pop("900002:4")
        results.write_text(json.dumps(stored))
        with self.assertRaisesRegex(ValueError, "results changed"):
            self.score()

    def test_results_cannot_precede_expectations(self):
        case = read(evaluation.register(self.draft, now=ATTACHED))
        with self.assertRaisesRegex(ValueError, "precede"):
            evaluation.attach(case, {}, now=RECORDED)
        with self.assertRaisesRegex(ValueError, "precede"):
            evaluation.attach(case, {}, now=ATTACHED.replace(microsecond=999))
        stamped = self.draft | {"expectations": case["expectations"]}
        with self.assertRaisesRegex(ValueError, "tool stamps"):
            evaluation.register(stamped | {"id": "hypothetical-backdated"})

    def test_case_cannot_be_in_both_splits(self):
        path = evaluation.register(self.draft, now=RECORDED)
        with self.assertRaisesRegex(ValueError, "two cases or splits"):
            evaluation.register(
                self.draft | {"id": "hypothetical-copy", "split": "evaluation"}
            )
        other = self.folder / "evaluation" / path.name
        other.parent.mkdir()
        other.write_text(path.read_text())
        with self.assertRaisesRegex(ValueError, "match its id and split"):
            evaluation.load()
        moved = read(path) | {"split": "evaluation"}
        other.write_text(json.dumps(moved))
        with self.assertRaisesRegex(ValueError, "both splits"):
            evaluation.load()

    def test_real_case_needs_sources_and_valid_scope(self):
        with self.assertRaisesRegex(ValueError, "official source"):
            evaluation.register(self.draft | {"hypothetical": False})
        review = self.draft["expectations"][0]
        for change in ({"affected": ["900002:9"]}, {"held": ["900002:3"]}):
            with self.assertRaises(ValueError):
                evaluation.register(self.draft | {"expectations": [review | change]})
        point = {"input": {"income": 1}, "before": True, "after": True}
        with self.assertRaisesRegex(ValueError, "spec domain"):
            evaluation.register(
                self.draft | {"expectations": [review | {"decisions": [point]}]}
            )

    def test_second_reviewer_disagreement(self):
        first = read(evaluation.register(self.draft, now=RECORDED))
        second = {
            "reviewer": "hypothetical-reviewer-2",
            "scope": ["900002:3", "900002:4", "900002:5", "900002:6", "900002:7"],
            "affected": ["900002:3", "900002:4", "900002:5"],
            "held": [],
            "decisions": [
                {
                    "input": {"income": 45000000, "existing": 1, "day": 90},
                    "before": True,
                    "after": True,
                }
            ],
        }
        with self.assertRaisesRegex(ValueError, "one expectation per reviewer"):
            evaluation.register(
                first
                | {"expectations": [*first["expectations"], second | first_name(first)]}
            )
        path = evaluation.register(
            first | {"expectations": [*first["expectations"], second]}, now=RECORDED
        )
        case = read(path)
        self.assertEqual(case["expectations"][0], first["expectations"][0])
        evaluation.attach(case, evaluation.detect(case, self.dbs), now=ATTACHED)
        report = self.score()
        gap = report["metrics"]["reviewer_disagreement"]
        self.assertEqual((gap["numerator"], gap["denominator"]), (2, 5))
        self.assertEqual(report["metrics"]["precision"]["value"], 1.0)
        self.assertEqual(report["cases"][0]["disputed"], ["900002:4"])
        self.assertEqual(report["cases"][0]["counts"]["disputed_decisions"], 1)
        self.assertEqual(report["sample"]["decision_points"], 1)

    def test_archive_needs_both_stored_editions(self):
        case = read(evaluation.register(self.draft, now=RECORDED))
        with (
            patch.dict("os.environ", clear=True),
            self.assertRaisesRegex(ValueError, "no archived edition"),
        ):
            evaluation.open_editions(case, Path("national.sqlite"))


def first_name(case):
    return {"reviewer": case["expectations"][0]["reviewer"].upper()}


class CounterexampleTests(Fixture):
    """Promotion follows the issue, draft and independent approval steps."""

    def setUp(self):
        super().setUp()
        wrong = deepcopy(self.draft["expectations"][0])
        wrong["decisions"][0]["after"] = False
        self.draft |= {"split": "evaluation", "expectations": [wrong]}
        self.id = self.prepare()[1]["id"]
        self.missed = {
            "case": "amendment",
            "id": self.id,
            "cause": "detection",
            "article": "900002:5",
            "expected": "candidate",
        }

    def approve(self, test, issue=42):
        doc = {
            "number": issue,
            "user": {"id": 1},
            "labels": [{"name": "legal-review"}],
            "url": f"https://api.github.com/repos/{REPO}/issues/{issue}",
            "html_url": f"https://github.com/{REPO}/issues/{issue}",
            "body": "가상 반례",
        }
        pending = draft(doc, test)
        comment = {
            "id": 7,
            "issue_url": doc["url"],
            "user": {"login": "reviewer", "id": 2, "type": "User"},
            "body": "/approve-case " + pending["sha256"],
        }
        fetch = {str(issue): doc, "comments/7": comment}.__getitem__
        result = authorize(pending, 7, {"reviewer"}, fetch)
        (self.approved / f"issue-{issue}.json").write_text(json.dumps(result))

    def findings(self):
        return evaluation.findings_of(self.id)[2]

    def test_findings_become_tests_by_cause(self):
        missed, wrong_link, decision = self.findings()
        self.assertEqual(
            evaluation.counterexample(missed, self.id, "detection"), self.missed
        )
        self.assertEqual(
            evaluation.counterexample(wrong_link, self.id, "expectation")["expected"],
            "candidate",
        )
        fix = evaluation.counterexample(decision, self.id, "spec")
        keep = evaluation.counterexample(decision, self.id, "expectation")
        self.assertEqual((fix["after"], keep["after"]), (False, True))
        with self.assertRaisesRegex(ValueError, "cause"):
            evaluation.counterexample(missed, self.id, "spec")

    def test_only_recorded_findings_can_be_promoted(self):
        for change in ({"article": "900002:3"}, {"expected": "excluded"}):
            with self.assertRaisesRegex(ValueError, "not a recorded counterexample"):
                source_hash(self.missed | change)
        with self.assertRaisesRegex(ValueError, "unknown amendment case"):
            source_hash(self.missed | {"id": "hypothetical-unknown"})

    def test_evaluation_case_needs_approval_before_regression(self):
        tmp = self.folder / "project"
        tmp.mkdir()
        (tmp / "baseline.json").write_text(json.dumps({"shortcut": self.missed}))
        with (
            patch("harness.checks.HERE", tmp),
            self.assertRaisesRegex(ValueError, "approved counterexample"),
        ):
            run(folder=self.approved)

    def test_approved_counterexample_is_replayed(self):
        self.approve(self.missed)
        decision = self.findings()[2]
        self.approve(evaluation.counterexample(decision, self.id, "expectation"), 43)
        report = self.score("evaluation")
        self.assertEqual(
            report["classification"],
            {"detection": 1, "unreviewed": 1, "expectation": 1},
        )
        saved = run(folder=self.approved)
        self.assertFalse(saved["errors"])
        self.assertEqual(saved["amendment_cases"], {"evaluation": 1, "with_results": 1})
        self.assertEqual(
            saved["amendments_awaiting_replay"],
            [{"id": "issue-42", "expected": "candidate", "actual": "excluded"}],
        )
        output = read(self.folder / "results" / f"{self.id}.json")["output"]
        replay = self.folder / "replay.json"
        replay.write_text(json.dumps({self.id: output}))
        failing = run(folder=self.approved, amendments=[replay])
        self.assertEqual([e["id"] for e in failing["errors"]], ["issue-42"])
        output["candidates"]["900002:5"] = {"status": "candidate"}
        replay.write_text(json.dumps({self.id: output}))
        fixed = run(folder=self.approved, amendments=[replay])
        self.assertFalse(fixed["errors"] or fixed["amendments_awaiting_replay"])

    def test_formula_counterexample_fails_until_the_spec_changes(self):
        decision = self.findings()[2]
        self.approve(evaluation.counterexample(decision, self.id, "spec"))
        errors = run(folder=self.approved)["errors"]
        self.assertEqual(
            errors,
            [{"id": "issue-42", "expected": [True, False], "actual": [True] * 2}],
        )
