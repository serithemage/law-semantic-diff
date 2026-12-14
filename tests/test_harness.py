import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from harness.checks import boundaries, run
from harness.intake import HERE, REPO, approved_cases, authorize, draft, verify_document
from lawdiff.io import read


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.case = read(HERE / "baseline.json")["expired-day-90"]
        self.issue = {
            "number": 42,
            "user": {"id": 1},
            "labels": [{"name": "legal-review"}],
            "url": f"https://api.github.com/repos/{REPO}/issues/42",
            "html_url": f"https://github.com/{REPO}/issues/42",
            "body": "### 검토 근거\n비공개 테스트 문자열\n### 회귀 테스트 입력 (선택)\n\n```json\n"
            + json.dumps(self.case)
            + "\n```\r\n",
        }
        self.pending = draft(self.issue)
        self.comment = {
            "id": 7,
            "issue_url": self.issue["url"],
            "user": {"login": "reviewer", "id": 2, "type": "User"},
            "body": "/approve-case " + self.pending["sha256"],
        }

    def fetch(self, key):
        return {"42": self.issue, "comments/7": self.comment}[key]

    def approve(self):
        return authorize(self.pending, 7, {"reviewer"}, self.fetch)

    def test_draft_is_not_approval(self):
        self.assertNotIn("비공개 테스트 문자열", str(self.pending))
        self.assertEqual(self.pending["payload"]["test"], self.case)
        with self.assertRaises(ValueError):
            verify_document(self.pending, "approved")
        with self.assertRaises(ValueError):
            authorize(self.pending, 7, set(), self.fetch)
        self.assertEqual(self.approve()["reviewer"], "reviewer")

    def test_ordinary_report(self):
        issue = {**self.issue, "body": "일반 문의"}
        doc = draft(issue)
        self.assertIsNone(doc["payload"]["test"])
        with self.assertRaises(ValueError):
            verify_document(doc, "pending")
        self.assertEqual(draft(issue, self.case)["payload"]["test"], self.case)

    def test_wrong_approval(self):
        for changes in (
            {"issue_url": "another issue"},
            {"body": "/approve-case stale"},
            {"user": {**self.comment["user"], "id": 1}},
            {"user": {**self.comment["user"], "type": "Bot"}},
        ):
            with patch.dict(self.comment, changes), self.assertRaises(ValueError):
                self.approve()

    def test_changed_body_and_tampering(self):
        with patch.dict(self.issue, body="changed"), self.assertRaises(ValueError):
            self.approve()
        doc = self.approve()
        doc["payload"]["test"]["after"] = True
        with self.assertRaises(ValueError):
            verify_document(doc, "approved")

    def test_untrusted_inputs(self):
        for value in [
            '{"case":"grant","case":"local"}',
            '{"case":"../../file"}',
            "null",
            "$(echo hi)",
        ]:
            with self.assertRaises(ValueError):
                draft({**self.issue, "body": "### 회귀 테스트 입력\n" + value})
        for bad in [True, -900, 1.2, "90"]:
            point = {**self.case["input"], "day": bad}
            with self.assertRaises(ValueError):
                draft(self.issue, {**self.case, "input": point})
        for change in [{"labels": []}, {"pull_request": {}}, {"html_url": "other"}]:
            with self.assertRaises(ValueError):
                draft({**self.issue, **change})

    def test_approved_case_is_replayed(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            doc = self.approve()
            file = folder / "issue-42.json"
            file.write_text(json.dumps(doc))
            with (
                patch("harness.intake.github", side_effect=self.fetch) as api,
                patch.dict("os.environ", LEGAL_REVIEWERS="reviewer"),
            ):
                self.assertEqual(
                    dict(approved_cases(folder, online=True)), {"issue-42": self.case}
                )
                self.assertEqual(api.call_count, 2)
            result = run(folder=folder)
            self.assertEqual(result["approved_ids"], ["issue-42"])
            self.assertFalse(result["errors"])
            wrong = deepcopy(self.case)
            wrong["after"] = True
            self.pending = draft(self.issue, wrong)
            self.comment["body"] = "/approve-case " + self.pending["sha256"]
            file.write_text(json.dumps(self.approve()))
            errors = run(folder=folder)["errors"]
            self.assertEqual(errors[0]["id"], "issue-42")

    def test_clipped_boundaries(self):
        spec = {
            "domain": {"age": [17, 20]},
            "before": ["age", ">=", 18],
            "after": ["age", ">=", 30],
        }
        self.assertEqual([row["age"] for row in boundaries(spec)], [17, 18, 19, 20])
