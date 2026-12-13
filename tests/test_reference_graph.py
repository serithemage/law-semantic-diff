import unittest

from experiments.references.graph import ROOT, SEED, build, extract, walk
from lawdiff.io import digest, read


class GraphTests(unittest.TestCase):
    def test_cycle_branch_and_external(self):
        corpus = {
            "법 제1조": "제1조(가) 제2조의3, 「다른법」 제2조제1항, 제2조의3",
            "법 제2조의3": "제2조의3(나) 제1조 및 제3조",
            "다른법 제2조": "제2조(다) 제999조",
            "법 제3조": "제3조",
        }
        nodes, edges = walk(corpus, "법 제1조", 1)
        self.assertEqual(len(nodes), 3)
        self.assertEqual(len(edges), 5)
        self.assertEqual(
            {e["to"]: e["status"] for e in edges},
            {
                "법 제1조": "included",
                "법 제2조의3": "included",
                "다른법 제2조": "included",
                "법 제3조": "limit",
                "다른법 제999조": "missing",
            },
        )
        graph, context = build(corpus, "", 2, "법 제1조")
        self.assertEqual(graph["nodes"]["법 제3조"], 2)
        self.assertEqual(context.count("(가)"), 1)

    def test_snapshot(self):
        page = """<input name="lsNm" value="법"><input name="lsiSeq" value="1"><input name="efYd" value="20200604">
        <p class="pty1_p4"><span>제7조(항목)</span> 내용<span class="sfon">개정</span></p>
        <p class="pty1_de2h">1. 제8조</p><p class="pty1_p4">제8조(목적)</p>"""
        self.assertEqual(
            extract(page, "법", "1", "20200604")["법 제7조"],
            "제7조(항목) 내용\n1. 제8조",
        )
        with self.assertRaises(ValueError):
            extract(page, "법", "1", "20220118")

    def test_replay(self):
        graph = read(ROOT / "references/graph.json")
        text = (ROOT / "references/context.txt").read_text()
        self.assertEqual(graph["context_sha256"], digest(text.encode()))
        self.assertTrue(text.startswith(SEED.read_text()))
        self.assertEqual(graph["nodes"]["지방자치법 제7조"], 3)
        for edge in graph["edges"]:
            self.assertIn(edge["quote"], text)
            self.assertEqual(edge["status"] == "included", edge["to"] in graph["nodes"])

    def test_expansion(self):
        from experiments.references.check import report

        result = report()
        for side in ("before", "after"):
            self.assertTrue(result["effect_of_context"][side]["equivalent"])
        self.assertTrue(any("제28조" in r for r in result["baseline"]["external"]))
        self.assertFalse(any("제28조" in r for r in result["expanded"]["external"]))
        self.assertIsNone(result["amendment"]["lost"])
        self.assertIn(result["amendment"]["gained"]["age"], range(18, 25))

    def test_return_boundary(self):
        from experiments.discovery.check import load
        from experiments.references.check import DIR, compare_contexts

        base, _ = load(SEED, ROOT / "discovery/runs/local.json")
        expanded, _ = load(DIR / "context.txt", DIR / "astra.json")
        expanded["spec"]["rules"]["late_official_return"]["all"][1][1] = "<="
        for result in compare_contexts(base["spec"], expanded["spec"]).values():
            self.assertEqual(result["gained"]["return_day"], -60)
            self.assertEqual(result["lost"]["days_before_election_at_return"], 60)
