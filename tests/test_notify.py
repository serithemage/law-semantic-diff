"""All statutes, subscribers and amendment texts here are fictional test fixtures."""

import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from national import notify
from national.build import INDEXES, SCHEMA
from national.relations import edges, index_names

LAWS = {
    "900001": {"법령명한글": "가상시험법", "법령약칭명": ""},
    "900002": {"법령명한글": "가상시험법 시행령", "법령약칭명": ""},
}
DECREE = [("1", "세부사항", "「가상시험법」 제3조에 따른 요건의 세부사항을 정한다.")]
BASE = {
    "1": ("목적", "이 법은 가상의 시험 절차를 정한다."),
    "2": ("정의", '"시험대상"이란 가상의 신청인을 말한다.'),
    "3": ("요건", "신청인은 18세 이상이어야 한다. 제5조에 따른 절차를 따른다."),
    "4": ("예외", "제3조에도 불구하고 위원회가 정하는 경우에는 그러하지 아니하다."),
    "5": ("절차", "신청은 서면으로 한다."),
}
SECOND = BASE | {
    "3": ("요건", "신청인은 17세 이상이어야 한다. 제5조에 따른 절차를 따른다."),
    "4": ("예외", "제5조에도 불구하고 위원회가 정하는 경우에는 그러하지 아니하다."),
    "5": ("절차", "시험대상은 신청서를 서면으로 낸다."),
}
THIRD = SECOND | {"3": BASE["3"], "5": ("절차", "시험대상은 신청서를 전자문서로 낸다.")}
EDITIONS = {
    "2031-01-01": BASE,
    "2031-02-01": SECOND,
    "2031-03-01": THIRD,
}


def write(path, act):
    content = {"900001": [(n, *row) for n, row in act.items()], "900002": DECREE}
    known = {f"{lid}:{n}" for lid, rows in content.items() for n, _, _ in rows}
    with closing(sqlite3.connect(path)) as db:
        db.executescript(SCHEMA)
        for lid, rows in content.items():
            db.execute(
                "insert into law values(?,?,'법률',?,'20310101','','fixture')",
                (lid, LAWS[lid]["법령명한글"], lid),
            )
            db.executemany(
                "insert into node values(?,?,?,?,?)",
                [(f"{lid}:{n}", lid, n, t, b) for n, t, b in [("*", "", ""), *rows]],
            )
            db.executemany(
                "insert into edge values(?,?,?,?,?,?)",
                edges(LAWS, rows, lid, index_names(LAWS), known),
            )
        db.executescript(INDEXES)
        db.commit()


class NoticeTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.manifests = {}
        files = {}
        for index, (day, act) in enumerate(EDITIONS.items()):
            sha = f"{index:064x}"
            files[sha] = folder / f"{day}.sqlite"
            write(files[sha], act)
            self.manifests[day] = {
                "as_of": day,
                "version": f"fixture-{day}",
                "sha256": sha,
                "checked_at": f"{day}T00:00:00+00:00",
            }
        self.database = files[f"{0:064x}"]
        self.enterContext(patch("national.notify.catalog", lambda: self.manifests))
        self.enterContext(
            patch(
                "national.notify.materialize",
                lambda database, manifests: [files[m["sha256"]] for m in manifests],
            )
        )
        self.files = files
        self.store = notify.SqliteStore(folder / "notices.sqlite")
        self.addCleanup(self.store.close)
        self.folder = folder

    def run_to(self, after, before=""):
        return notify.run(self.database, self.store, after, before)

    def subjects(self, outcome, subscriber):
        return {
            e["notice"]["subject"]: e
            for e in outcome["outbox"]
            if e["subscriber"] == subscriber
        }

    def test_bundle_separates_inferred_candidates(self):
        self.store.subscribe("검토자-가", "가상시험법")
        self.store.subscribe("검토자-나", "가상 시험법", "제3조")
        outcome = self.run_to("2031-02-01", "2031-01-01")
        self.assertEqual(outcome["errors"], [])
        wide = self.subjects(outcome, "검토자-가")
        self.assertEqual(
            set(wide),
            {
                "text:900001:3",
                "text:900001:4",
                "text:900001:5",
                "link:900001:4>900001:3",
                "link:900001:4>900001:5",
                "link:900001:5>900001:2",
            },
        )
        self.assertEqual(
            {s: e["notice"]["basis"] for s, e in wide.items() if s[0] == "l"},
            {
                "link:900001:4>900001:3": "explicit",
                "link:900001:4>900001:5": "explicit",
                "link:900001:5>900001:2": "inferred",
            },
        )
        entry = wide["text:900001:3"]
        self.assertEqual(entry["type"], "new")
        self.assertIn("17세", entry["notice"]["after"]["text"])
        self.assertIn("18세", entry["notice"]["before"]["text"])
        citing = entry["notice"]["related"][0]
        self.assertEqual([r["id"] for r in citing["citing_explicit"]], ["900002:1"])
        self.assertEqual(citing["edition"], "fixture-2031-02-01")
        meta = entry["report"]
        self.assertEqual(
            [e["version"] for e in meta["inputs"]["editions"]],
            ["fixture-2031-01-01", "fixture-2031-02-01"],
        )
        self.assertEqual(meta["tool"], notify.tool())
        self.assertEqual(meta["review"], {"status": "unreviewed"})
        self.assertIn("법적 영향을 뜻하지 않습니다", entry["note"])
        doc = json.loads(self.store.report(meta["id"]))
        self.assertEqual(
            [n["subject"] for n in doc["result"]["inferred_candidates"]],
            ["link:900001:5>900001:2"],
        )
        self.assertEqual(
            set(self.subjects(outcome, "검토자-나")),
            {"text:900001:3", "link:900001:4>900001:3"},
        )

    def test_reruns_and_overlapping_pairs_do_not_repeat(self):
        self.store.subscribe("검토자-가", "가상시험법")
        first = self.run_to("2031-02-01", "2031-01-01")
        self.assertEqual(len(first["outbox"]), 6)
        again = self.run_to("2031-02-01", "2031-01-01")
        self.assertEqual(again["outbox"], [])
        self.assertEqual(again["skipped"][0]["reason"], "already_processed")
        overlap = self.subjects(self.run_to("2031-03-01", "2031-01-01"), "검토자-가")
        self.assertNotIn("text:900001:4", overlap)
        self.assertEqual(self.run_to("2031-03-01", "2031-01-01")["outbox"], [])
        self.assertEqual(self.run_to("2031-02-01")["outbox"], [])
        self.assertEqual(len(self.store.outbox()), 6 + len(overlap))

    def test_ledger_alone_blocks_the_same_change(self):
        manifests = list(self.manifests.values())
        wide = notify.between(self.database, "가상시험법", "", manifests[::2])
        narrow = notify.between(self.database, "가상시험법", "", manifests[:2])
        with self.store.transaction():
            self.store.save_report(narrow)
            self.store.save_report(wide)
            self.assertEqual(len(notify.deliver(self.store, "검토자-다", narrow)), 6)
            self.assertEqual(notify.deliver(self.store, "검토자-다", narrow), [])
            later = notify.deliver(self.store, "검토자-다", wide)
        sent = {e["notice"]["subject"]: e for e in self.store.outbox(since=6)}
        self.assertEqual(len(later), len(sent))
        self.assertEqual(set(sent), {"text:900001:5"})
        ids = {n["subject"]: n["id"] for n in narrow["result"]["notices"]}
        same = {n["subject"]: n["id"] for n in wide["result"]["notices"]}
        self.assertEqual(ids["text:900001:4"], same["text:900001:4"])
        with self.store.transaction():
            self.assertEqual(notify.deliver(self.store, "검토자-다", narrow), [])

    def test_correction_references_original(self):
        self.store.subscribe("검토자-가", "가상시험법")
        first = self.subjects(self.run_to("2031-02-01", "2031-01-01"), "검토자-가")
        second = self.subjects(self.run_to("2031-03-01"), "검토자-가")
        self.assertEqual(set(second), {"text:900001:3", "text:900001:5"})
        for subject, relation in (
            ("text:900001:3", "reverted"),
            ("text:900001:5", "revised"),
        ):
            entry = second[subject]
            self.assertEqual(entry["type"], "correction")
            self.assertEqual(entry["relation"], relation)
            self.assertEqual(entry["corrects"], first[subject]["notice"]["id"])
            self.assertNotEqual(entry["notice"]["id"], entry["corrects"])

    def test_unsubscribe_stops_later_notices(self):
        self.store.subscribe("검토자-가", "가상시험법")
        self.store.subscribe("검토자-나", "가상시험법", "3")
        self.store.subscribe("검토자-나", "가상시험법", "5")
        self.run_to("2031-02-01", "2031-01-01")
        self.assertEqual(self.store.unsubscribe("검토자-나", "가상시험법", "제3조"), 1)
        self.assertEqual(self.store.unsubscribe("검토자-가", "가상시험법"), 1)
        outcome = self.run_to("2031-03-01")
        self.assertEqual(
            [(e["subscriber"], e["notice"]["subject"]) for e in outcome["outbox"]],
            [("검토자-나", "text:900001:5")],
        )
        self.assertEqual(self.store.scopes(), {("검토자-나", "가상시험법"): ["5"]})

    def test_new_subscription_starts_at_the_edition_and_errors_hold_the_cursor(self):
        self.store.subscribe("검토자-가", "가상시험법")
        self.store.subscribe("검토자-나", "가상시험법", "99")
        self.store.subscribe("검토자-다", "없는가상법")
        outcome = self.run_to("2031-02-01")
        self.assertEqual(outcome["outbox"], [])
        self.assertEqual({s["reason"] for s in outcome["skipped"]}, {"baseline"})
        outcome = self.run_to("2031-03-01")
        self.assertEqual({e["subscriber"] for e in outcome["outbox"]}, {"검토자-가"})
        self.assertEqual(
            {e["subscriber"] for e in outcome["errors"]}, {"검토자-나", "검토자-다"}
        )
        self.assertEqual(
            self.store.cursor("검토자-나", "가상시험법")["as_of"], "2031-02-01"
        )
        with self.assertRaises(ValueError):
            self.run_to("2031-04-01")

    def test_removed_article_is_reported_once_and_does_not_block_later_runs(self):
        gone = {n: row for n, row in THIRD.items() if n != "4"}
        later = gone | {"5": ("절차", "시험대상은 신청서를 우편으로 낸다.")}
        for index, (day, act) in enumerate(
            {"2031-04-10": gone, "2031-05-10": later}.items(), start=10
        ):
            sha = f"{index:064x}"
            self.files[sha] = self.folder / f"{day}.sqlite"
            write(self.files[sha], act)
            self.manifests[day] = {
                "as_of": day,
                "version": f"fixture-{day}",
                "sha256": sha,
                "checked_at": f"{day}T00:00:00+00:00",
            }
        self.store.subscribe("검토자-가", "가상시험법", "4")
        self.store.subscribe("검토자-가", "가상시험법", "5")
        self.store.subscribe("검토자-나", "가상시험법", "99")
        self.run_to("2031-03-01")
        outcome = self.run_to("2031-04-10")
        self.assertEqual(
            self.subjects(outcome, "검토자-가")["text:900001:4"]["notice"]["change"],
            "deleted",
        )
        outcome = self.run_to("2031-05-10")
        self.assertEqual([e["subscriber"] for e in outcome["errors"]], ["검토자-나"])
        self.assertEqual(
            {s for s in self.subjects(outcome, "검토자-가") if s.startswith("text:")},
            {"text:900001:5"},
        )
        self.assertEqual(
            self.store.cursor("검토자-가", "가상시험법")["as_of"], "2031-05-10"
        )

    def test_second_reviewer_replays_identical_bytes(self):
        self.store.subscribe("검토자-가", "가상시험법", "3")
        outcome = self.run_to("2031-02-01", "2031-01-01")
        key = outcome["outbox"][0]["report"]["id"]
        self.store.review(key, "reviewed", "검토자-라")
        saved = self.store.report(key)
        self.assertEqual(
            json.loads(saved)["review"],
            {"status": "reviewed", "reviewer": "검토자-라"},
        )
        fresh, same = notify.replay(self.database, saved)
        self.assertTrue(same)
        self.assertEqual(fresh.encode(), saved.encode())
        path = self.folder / "report.json"
        path.write_text(saved)
        out = io.StringIO()
        with redirect_stdout(out):
            notify.main(["--database", str(self.database), "replay", str(path)])
        self.assertEqual(out.getvalue().encode(), path.read_bytes())
        doc = json.loads(saved)
        recorded = {k: doc[k] for k in ("tool", "inputs", "review")}
        self.assertEqual(notify.replay(self.database, json.dumps(recorded))[0], saved)
        doc["inputs"]["editions"][1] = notify.ident(self.manifests["2031-03-01"])
        self.assertFalse(notify.replay(self.database, notify.canonical(doc))[1])
        path.write_text(notify.canonical(doc))
        with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()):
            notify.main(["--database", str(self.database), "replay", str(path)])
        doc["tool"]["version"] = "0.0.0"
        with self.assertRaises(ValueError):
            notify.replay(self.database, notify.canonical(doc))

    def amendment_spec(self, **changes):
        return {
            "law": "가상시험법",
            "visibility": "public",
            "kind": "hypothetical",
            "articles": [
                {
                    "number": "제3조",
                    "text": "시험대상은 16세 이상이어야 한다. 제4조에 따른다.",
                },
                {"number": "5", "delete": True},
                {"number": "6", "title": "신설", "text": "제3조를 준용한다."},
            ],
        } | changes

    def test_amendment_uses_current_edition_and_is_labelled(self):
        doc = notify.amendment(self.database, self.amendment_spec())
        self.assertEqual(
            doc["inputs"]["editions"], [notify.ident(self.manifests["2031-03-01"])]
        )
        self.assertTrue(doc["amendment"]["hypothetical"])
        self.assertIn("가상 개정안", doc["amendment"]["label"])
        self.assertEqual(doc["amendment"]["graph_check"]["not_rebuilt"], 0)
        self.assertEqual(doc["amendment"]["graph_check"]["only_rebuilt"], 0)
        result = doc["result"]
        self.assertEqual(result["before"]["edition"]["version"], "fixture-2031-03-01")
        self.assertTrue(result["after"]["edition"]["not_in_force"])
        found = {
            n["subject"]: n for n in result["notices"] + result["inferred_candidates"]
        }
        self.assertEqual(
            {s: n["change"] for s, n in found.items() if s.startswith("text")},
            {
                "text:900001:3": "edited",
                "text:900001:5": "deleted",
                "text:900001:6": "added",
            },
        )
        self.assertEqual(found["link:900001:3>900001:4"]["basis"], "explicit")
        self.assertEqual(found["link:900001:3>900001:2"]["basis"], "inferred")
        self.assertEqual(found["link:900001:6>900001:3"]["change"], "link_added")
        self.assertEqual(
            [r["id"] for r in found["text:900001:3"]["related"][0]["citing_explicit"]],
            ["900002:1"],
        )
        saved = notify.canonical(doc)
        self.assertEqual(notify.replay(self.database, saved), (saved, True))
        dated = notify.amendment(
            self.database, self.amendment_spec(), as_of="2031-01-01"
        )
        self.assertEqual(
            dated["result"]["before"]["edition"]["version"], "fixture-2031-01-01"
        )
        public = self.amendment_spec(
            kind="published", source={"url": "https://example.invalid/bill/1"}
        )
        self.assertFalse(
            notify.amendment(self.database, public)["amendment"]["hypothetical"]
        )
        self.assertEqual(self.store.outbox(), [])

    def test_private_or_malformed_drafts_are_refused(self):
        for changes in ({"visibility": "private"}, {"visibility": None}):
            with self.assertRaisesRegex(ValueError, "비공개 초안은 지원하지 않습니다"):
                notify.amendment(self.database, self.amendment_spec(**changes))
        for changes in (
            {"kind": "published"},
            {"kind": "draft"},
            {"retention": "30d"},
            {"articles": [{"number": "3"}]},
            {
                "articles": [
                    {"number": "3", "text": "가"},
                    {"number": "제3조", "text": "나"},
                ]
            },
            {"articles": [{"number": "9", "delete": True}]},
        ):
            with self.assertRaises(ValueError):
                notify.amendment(self.database, self.amendment_spec(**changes))

    def test_cli_round_trip(self):
        base = ["--store", str(self.folder / "cli.sqlite"), "--database"]
        base.append(str(self.database))

        def call(*args):
            out = io.StringIO()
            with redirect_stdout(out):
                notify.main([*base, *args])
            return out.getvalue()

        call("subscribe", "검토자-가", "가상시험법", "제3조", "제5조")
        call("unsubscribe", "검토자-가", "가상시험법", "제5조")
        self.assertEqual(json.loads(call("subscriptions"))[0]["numbers"], ["3"])
        sent = json.loads(
            call("run", "--before", "2031-01-01", "--after", "2031-02-01")
        )
        self.assertEqual(len(sent["outbox"]), 2)
        self.assertEqual(json.loads(call("outbox", "--since", "1"))[0]["seq"], 2)
        key = sent["outbox"][0]["report"]["id"]
        reviewed = call("review", key, "in_review", "--reviewer", "검토자-라")
        self.assertEqual(call("export", key), reviewed)
        spec = self.folder / "amendment.json"
        spec.write_text(json.dumps(self.amendment_spec()))
        self.assertIn("가상 개정안", call("amendment", str(spec)))


if __name__ == "__main__":
    unittest.main()
