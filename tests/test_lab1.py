"""Verify the fixtures and published experiments without model dependencies."""

import unittest
from itertools import product

from ml import lab1


class Lab1Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {case["id"]: case for case in lab1.read(lab1.CASES)}
        cls.articles = lab1.read(lab1.KB)

    def test_examples(self):
        self.assertEqual(len(lab1.read(lab1.CASES)), 10)
        self.assertEqual(list(self.cases), [f"{i:02}" for i in range(1, 11)])
        for c in self.cases.values():
            with self.subTest(id=c["id"]):
                self.assertEqual(c["source"], "synthetic")
                gold = c["expected"]
                self.assertIn(gold["route"], lab1.ROUTES)
                self.assertEqual(
                    gold["priority"], "high" if gold["route"] == "urgent" else "normal"
                )
                if c["article"] is not None or gold["route"] == "answer":
                    self.assertIn(c["article"], self.articles)

    def test_pair(self):
        first, repeat = self.cases["01"], self.cases["06"]
        self.assertEqual(first["message"], repeat["message"])
        self.assertNotEqual(first["context"], repeat["context"])
        self.assertEqual(first["expected"]["route"], "answer")
        self.assertEqual(repeat["expected"]["route"], "human")

    def test_prompt_boundaries(self):
        for case in self.cases.values():
            self.assertEqual(
                lab1.question(case, self.articles, False), "Заявка: " + case["message"]
            )
            q = lab1.question(case, self.articles, True)
            self.assertIn(case["context"], q)
            self.assertNotIn(case["expected"]["check"], q)
            self.assertEqual(
                q, lab1.question({**case, "expected": None}, self.articles, True)
            )

    def test_recorded_experiments(self):
        methods = ["rules", "direct", "context"]
        for filename, scores in [
            ("results.json", [8, 4, 4]),
            ("numbered.json", [8, 3, 3]),
        ]:
            data = lab1.read(lab1.REPORT.with_name(filename))
            self.assertEqual(data["weights_sha256"], lab1.SHA)
            self.assertEqual(data["cases_sha256"], lab1.digest(lab1.CASES))
            self.assertEqual(data["kb_sha256"], lab1.digest(lab1.KB))
            self.assertCountEqual(
                [(r["id"], r["method"]) for r in data["rows"]],
                list(product(self.cases, methods)),
            )
            actual = dict.fromkeys(methods, 0)
            for row in data["rows"]:
                case = self.cases[row["id"]]
                predicted = row["route"]
                actual[row["method"]] += int(predicted == case["expected"]["route"])
                if row["method"] == "rules":
                    self.assertEqual(predicted, lab1.rules(case["message"]))
                else:
                    text = row["calls"][0]["text"]
                    route = (
                        lab1.ROUTES[int(text) - 1]
                        if filename == "numbered.json"
                        else text
                    )
                    self.assertEqual(predicted, route)
                    self.assertGreater(row["seconds"], 0)
                    for call in row["calls"]:
                        self.assertGreater(call["input"], 0)
                        self.assertGreater(call["output"], 0)
            self.assertEqual(list(actual.values()), scores)
