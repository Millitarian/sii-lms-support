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
            json.loads(get("/health")), {"status": "ok", "mode": "demo", "cases": 18}
        )
        items = json.loads(get("/api/examples"))
        self.assertEqual(len(items), 18)
        for item in items:
            case_id = item["id"]
            self.assertNotIn("expected", item)
            data = json.loads(get("/api/examples/" + case_id))
            self.assertIn(data["route"], ("answer", "admin", "clarify"))
            self.assertEqual(
                data["priority"], "high" if case_id in {"03", "10"} else "normal"
            )
            self.assertEqual(bool(data["article"]), data["route"] == "answer")
            if data["citation"]:
                url = data["citation"]["href"].split("#")[0]
                self.assertIn(data["article"], get(url).decode("utf8"))
            if case_id in {"03", "04", "06", "08", "09", "10", "16", "17"}:
                self.assertEqual(data["route"], "admin")

    def test_reference_permissions(self):
        for path in (
            "/api/examples/16/sources/draft?role=editor",
            "/api/examples/17/sources/group?assigned_group=true",
            "/api/examples/06/sources/order",
            "/api/examples/04/sources/about",
        ):
            with self.assertRaises(HTTPError) as error:
                get(path)
            self.assertEqual(error.exception.code, 404)

    def test_unknown(self):
        for path in ("/api/examples/99", "/.env", "/docs/experiments/results.json"):
            with self.assertRaises(HTTPError) as error:
                get(path)
            self.assertEqual(error.exception.code, 404)


if __name__ == "__main__":
    BASE = sys.argv.pop(1).rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8080"
    unittest.main(verbosity=2)
