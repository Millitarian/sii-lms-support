"""Exercise the running demo from outside its container."""

import json
import sys
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen


def get(path):
    with urlopen(BASE + path, timeout=8) as response:
        return response.read()


class DemoTests(unittest.TestCase):
    def test_frontend(self):
        self.assertIn(b"main.js", get("/"))
        self.assertGreater(len(get("/main.js")), 1000)
        self.assertGreater(len(get("/main.css")), 1000)

    def test_examples(self):
        self.assertEqual(
            json.loads(get("/health")), {"status": "ok", "mode": "demo", "cases": 10}
        )
        items = json.loads(get("/api/examples"))
        self.assertEqual(len(items), 10)
        for item, expected in zip(
            items,
            [
                "answer",
                "answer",
                "urgent",
                "human",
                "clarify",
                "human",
                "answer",
                "human",
                "human",
                "urgent",
            ],
            strict=True,
        ):
            with self.subTest(id=item["id"]):
                self.assertNotIn("expected", item)
                data = json.loads(get("/api/examples/" + item["id"]))
                self.assertEqual(data["route"], expected)
                self.assertEqual(
                    data["priority"], "high" if expected == "urgent" else "normal"
                )
                self.assertEqual(bool(data["article"]), expected == "answer")

    def test_unknown(self):
        for path in ("/api/examples/99", "/.env", "/docs/experiments/results.json"):
            with self.assertRaises(HTTPError) as error:
                get(path)
            self.assertEqual(error.exception.code, 404)


if __name__ == "__main__":
    BASE = sys.argv.pop(1).rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8080"
    unittest.main(verbosity=2)
