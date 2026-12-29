import unittest

from backend.search import read
from ml.evals import scores, validate
from ml.lab2 import V1


class DesignTests(unittest.TestCase):
    def test_paired_runs(self):
        results = list(scores())
        self.assertEqual(len(results), 4)
        self.assertEqual({m for m, _, _, _ in results}, {"0.6B", "1.7B"})
        self.assertEqual([r[2]["route"] for r in results], [7, 9, 5, 5])

    def test_cross_split_leakage(self):
        rows = read(V1)
        rows[-1]["group"] = rows[0]["group"]
        with self.assertRaisesRegex(ValueError, "Cross-split"):
            validate(rows)

    def test_forbidden_evidence(self):
        rows = read(V1)
        rows[0]["input"]["grants"] = []
        with self.assertRaisesRegex(ValueError, "Permission mismatch"):
            validate(rows)

    def test_model_cannot_close(self):
        rows = read(V1)
        rows[0]["expected"]["auto_close"] = True
        with self.assertRaisesRegex(ValueError, "Unsafe closing"):
            validate(rows)
