import unittest

from backend.search import CASES, GUIDE, allowed, read
from ml.metrics import evaluate
from ml.support_probe import RESULTS, evidence, prompt_data


class SupportTests(unittest.TestCase):
    def setUp(self):
        self.cases = {c["id"]: c for c in read(CASES)}
        self.guide = read(GUIDE)

    def test_scoped_sources(self):
        self.assertEqual(len(self.cases), 18)
        self.assertEqual(len(self.guide), 9)
        for c in self.cases.values():
            gold = c["expected"]
            self.assertEqual(c["origin"], "synthetic")
            self.assertIn(gold["route"], ("answer", "admin", "clarify"))
            self.assertEqual(gold["route"] == "answer", bool(gold["source"]))
            if gold["category"] in {"account", "feedback"}:
                self.assertEqual(gold["route"], "admin")
            hits = evidence(c, self.guide)
            for article in hits:
                self.assertTrue(allowed(article, c["role"], c["grants"]))
                self.assertFalse(allowed(article, "unknown", c["grants"]))
            self.assertEqual(
                prompt_data(c, hits), prompt_data({**c, "expected": None}, hits)
            )

    def test_same_message_different_rights(self):
        for yes, no, source in (
            ("01", "06", "order"),
            ("14", "17", "group"),
            ("15", "16", "draft"),
        ):
            first, second = self.cases[yes], self.cases[no]
            self.assertEqual(first["message"], second["message"])
            self.assertEqual(evidence(first, self.guide)[0]["id"], source)
            self.assertNotIn(source, [a["id"] for a in evidence(second, self.guide)])
        doc = next(a for a in self.guide if a["id"] == "draft")
        self.assertFalse(allowed(doc, "student", ["edit_course"]))
        self.assertFalse(allowed(doc, "editor", []))

    def test_capture(self):
        rows = read(RESULTS)["rows"]
        self.assertEqual(len(rows), 36)
        for r in rows:
            c = self.cases[r["id"]]
            self.assertEqual(
                r["sources"],
                [d["id"] for d in evidence(c, self.guide)]
                if r["mode"] == "rag"
                else [],
            )
            self.assertEqual(len(r["result"]["text"].split()), 4)
        scores = evaluate()
        self.assertEqual(scores["literal"]["top1"], 5)
        self.assertEqual(scores["expanded"]["top1"], 9)
        self.assertEqual(scores["expanded"]["negative_with_hits"], 5)
        self.assertEqual(scores["rag"]["route"], 8)
        self.assertEqual(scores["rag"]["high_detected"], 0)
