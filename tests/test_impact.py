import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from lawdiff import verify_versions
from lawdiff.io import read
from national.build import SCHEMA
from national.impact import evaluate, prepare, run

HERE = Path(__file__).resolve().parents[1] / "impact"
ROOT = "001725:15"
VOTE = "001723:9"


def sample():
    model = json.loads(read(HERE / "records/001.json")["raw"])
    data = {
        "root": ROOT,
        "paths": dict.fromkeys(model["decisions"]),
        "articles": {k: {"body": v["quote"]} for k, v in model["decisions"].items()},
    }
    return data, model


class PipelineTest(unittest.TestCase):
    def test_reference_and_counterexample(self):
        data, model = sample()
        expected = {
            "domain": model["domain"],
            "before": {"all": [["age", ">=", 18], ["citizen", "==", 1]]},
            "after": {"all": [["age", ">=", 17], ["citizen", "==", 1]]},
        }
        candidate = {
            "domain": model["domain"],
            "rules": model["rules"],
            "before": model["decisions"][VOTE]["predicate"],
            "after": model["replacement"],
        }
        for v in verify_versions(expected, candidate).values():
            self.assertTrue(v["equivalent"])
        result = evaluate(data, model)
        self.assertEqual(result[VOTE]["delta"]["gained"], {"age": 17, "citizen": 1})
        self.assertEqual(result["001725:221"]["status"], "unrelated")

    def test_all_batches_use_same_amendment(self):
        files = sorted((HERE / "records").glob("*.json"))
        self.assertEqual(len(files), 5)
        for file in files:
            model = json.loads(read(file)["raw"])
            self.assertEqual(model["domain"]["age"], [0, 120])
            self.assertEqual(model["domain"]["citizen"], [0, 1])
            reference = {
                "domain": model["domain"],
                "before": {"all": [["age", ">=", 18], ["citizen", "==", 1]]},
                "after": {"all": [["age", ">=", 17], ["citizen", "==", 1]]},
            }
            spec = {
                "domain": model["domain"],
                "rules": model["rules"],
                "before": {"ref": "changed"},
                "after": model["replacement"],
            }
            for result in verify_versions(reference, spec).values():
                self.assertTrue(result["equivalent"], file)

    def test_no_change_not_review(self):
        data, model = sample()
        model["replacement"] = model["rules"]["changed"]
        self.assertEqual(evaluate(data, model)[VOTE]["status"], "equivalent")
        model["decisions"][VOTE]["quote"] = "invented"
        self.assertEqual(evaluate(data, model)[VOTE]["status"], "review")

    def test_unconnected(self):
        data, model = sample()
        model["decisions"][VOTE]["predicate"] = ["age", ">=", 18]
        with self.assertRaisesRegex(ValueError, "disconnected"):
            evaluate(data, model)

    def test_abstain(self):
        data, _ = sample()
        result = evaluate(data, {"abstain": "정보 부족"})
        self.assertEqual(set(result), set(data["paths"]))
        self.assertTrue(all(r["status"] == "review" for r in result.values()))

    def test_reverse_and_validation(self):
        proposal = read(HERE / "proposal.json")
        with closing(sqlite3.connect(":memory:")) as db, TemporaryDirectory() as tmp:
            db.executescript(SCHEMA)
            db.execute(
                "insert into law values('001725','공직선거법','법률','285629','20261023','','')"
            )
            for n in (15, 37, 38):
                db.execute(
                    "insert into node values(?,?,?,?,?)",
                    (f"001725:{n}", "001725", str(n), "", proposal["original"]),
                )
            for a, b in [(37, 15), (38, 37), (15, 38)]:
                db.execute(
                    "insert into edge values(?,?,?,?,?,?)",
                    (f"001725:{a}", f"001725:{b}", "인용", "명시", "문구", None),
                )
            plan = prepare(db, proposal, 2)
            self.assertEqual(plan["paths"]["001725:38"], ["001725:37", "001725:38"])
            self.assertEqual(run(db, plan, Path(tmp))["counts"], {"error": 2})
            for patch in [
                {"mst": "000"},
                {"original": "없는 내용"},
                {"replacement": proposal["original"]},
            ]:
                with self.assertRaises(ValueError):
                    prepare(db, {**proposal, **patch})
