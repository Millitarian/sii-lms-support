"""Exercise the running demo from outside its container."""

import json
import sys
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4


def get(path):
    with urlopen(BASE + path, timeout=8) as response:
        return response.read()


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.headers = {"X-Demo-Desk": uuid4().hex, "Content-Type": "application/json"}

    def desk(self, viewer, **command):
        url = BASE + "/api/desk"
        body = None
        if command:
            body = json.dumps({"viewer": viewer, **command}).encode()
        else:
            url += "?viewer=" + viewer
        with urlopen(Request(url, body, self.headers), timeout=23) as response:
            return json.load(response)

    def test_chat_and_inbox(self):
        row = self.desk("anna", action="create", text="Что такое ТФ?")
        key = row["id"]
        self.assertEqual(row["status"], "open")
        self.assertEqual(row["messages"][-1]["links"][0]["title"], "Трудовая функция")
        self.assertNotIn("grants", row)
        admin = self.desk("admin")
        self.assertEqual(row["messages"][-1]["engine"], admin["engine"])
        self.assertEqual(admin["tickets"][0]["id"], key)
        self.desk(
            "admin", action="send", key=key, revision=1, text="Могу ещё чем-то помочь?"
        )
        self.assertEqual(
            self.desk("anna")["tickets"][0]["messages"][-1]["author"], "admin"
        )
        self.desk("admin", action="close", key=key, revision=2)
        self.assertEqual(self.desk("anna")["tickets"][0]["status"], "closed")
        opened = self.desk("anna", action="reopen", key=key, revision=3)
        self.assertEqual(opened["status"], "open")
        self.assertEqual(len(opened["messages"]), 5)

    def test_desk_errors(self):
        for code, args in [
            (404, {"viewer": "anna", "action": "close", "key": "09", "revision": 1}),
            (409, {"viewer": "admin", "action": "close", "key": "03", "revision": 0}),
            (
                400,
                {
                    "viewer": "admin",
                    "action": "send",
                    "key": "03",
                    "revision": 1,
                    "text": "   ",
                },
            ),
        ]:
            with self.assertRaises(HTTPError) as error:
                self.desk(**args)
            self.assertEqual(error.exception.code, code)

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
