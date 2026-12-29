"""Offline contract and PostgreSQL checks for each critical support flow."""

import os
import time
import unittest
import uuid
from unittest.mock import patch

from pydantic import ValidationError

from backend import triage
from backend.desk import ticket
from backend.postgres import PostgresDesk
from ml.models import baseline
from ml.tools.reader import get_article


class Tool(unittest.TestCase):
    def test_permissions_schema_deadline(self):
        scope = {
            "role": "teacher",
            "grants": ["assigned_group"],
            "permitted": {("group", 1)},
            "request_id": uuid.uuid4(),
        }
        query = {"id": "group", "version": 1}
        self.assertEqual(get_article(query, **scope)["id"], "group")
        for change in [{"grants": []}, {"role": "student"}, {"permitted": set()}]:
            with self.assertRaises(PermissionError):
                get_article(query, **{**scope, **change})
        with self.assertRaises(ValidationError):
            get_article({**query, "status": "closed"}, **scope)
        with self.assertRaises(TimeoutError):
            get_article(query, **scope, timeout=0.01, read=lambda _: time.sleep(0.12))
        with (
            patch.dict(os.environ, {"SUPPORT_MODEL": "gateway"}),
            patch.object(baseline.reader, "select", return_value=query),
            patch.object(baseline.reader, "get_article", side_effect=TimeoutError()),
        ):
            r = baseline.analyze(
                ticket("ivan", "Test"),
                "Как проверить практики этой группы?",
                False,
                uuid.uuid4(),
            )
            self.assertEqual((r["route"], r["sources"]), ("admin", []))

    def test_contact_and_cache(self):
        from ml.tools import cache

        t = ticket("anna", "Test")
        item, _ = baseline.payload(t, "Что такое ТФ?", False)
        key = cache.key_for(item, "gateway", "v1")
        self.assertIsNotNone(key)
        for modify in [
            {"facts": "Личный прогресс"},
            {"history": ["Реплика"]},
            {"message": "Вопрос о другом курсе"},
            {"evidence": []},
        ]:
            self.assertIsNone(cache.key_for({**item, **modify}, "gateway", "v1"))
        self.assertNotEqual(key, cache.key_for(item, "gateway", "v2"))
        self.assertNotEqual(
            key, cache.key_for({**item, "role": "editor"}, "gateway", "v1")
        )


class Integration(unittest.TestCase):
    def setUp(self):
        self.db = PostgresDesk(os.environ["SUPPORT_DB"])
        self.space = uuid.uuid4().hex

    def send(self, text, profile="anna", **kw):
        return self.db.apply(
            self.space, profile, "create", text=text, client_key=uuid.uuid4(), **kw
        )

    def state(self, row):
        with self.db.connect() as db:
            return db.execute(
                """SELECT b.mode,b.finished,b.alert,u.requests,u.tokens,u.reserved,d.applied_route,d.priority
             FROM request_budget b JOIN daily_usage u USING(owner_ref,day) JOIN decisions d USING(request_id)
             WHERE b.request_id=%s""",
                (row["request_id"],),
            ).fetchone()

    def test_UC01_group_revoked_and_foreign(self):
        query = "Как проверить практики этой группы?"
        ok = self.send(query, "ivan", target="group-7")
        self.assertEqual(self.state(ok)["applied_route"], "answer")
        self.assertEqual(ok["messages"][-1]["sources"], ["group"])
        other = self.send(query, "ivan", target="group-3")
        self.assertEqual(other["route"], "admin")
        self.assertFalse(other["messages"][-1]["sources"])
        with self.db.connect() as db:
            logged = db.execute(
                "SELECT state FROM triage_log WHERE component='guard' AND request_id=%s",
                (other["request_id"],),
            ).fetchone()
            self.assertEqual(logged["state"], "scope_denied")
        with self.db.connect() as db:
            db.execute(
                "INSERT INTO scope_revocations VALUES (%s,'ivan','assigned_group')",
                (self.space,),
            )
        old = next(r for r in self.db.list(self.space, "ivan") if r["id"] == ok["id"])
        self.assertFalse(old["messages"][-1]["sources"])
        self.assertIn("Доступ", old["messages"][-1]["text"])
        self.assertEqual(self.send(query, "ivan")["route"], "admin")
        self.assertEqual(self.db.list(self.space, "anna"), [])

    def test_UC02_single_question(self):
        row = self.send("Не получается загрузить")
        self.assertEqual(row["route"], "clarify")
        after = self.db.apply(
            self.space, "anna", "send", row["id"], row["revision"], "Не знаю"
        )
        self.assertEqual(after["route"], "admin")
        self.assertEqual(
            sum(m.get("clarification", False) for m in after["messages"]), 1
        )

    def test_UC03_urgency_and_missing_evidence(self):
        high = self.send("У всей группы белый экран на аттестации")
        regular = self.send("Помогите восстановить аккаунт")
        for row, priority in ((high, "high"), (regular, "normal")):
            state = self.state(row)
            self.assertEqual(
                (state["applied_route"], state["priority"]), ("admin", priority)
            )
        self.assertEqual(
            self.send("Как восстановить прошлую версию урока?", "maria")["route"],
            "admin",
        )

    def test_UC04_reopen_keeps_number(self):
        def event(r, profile, kind, text=""):
            return self.db.apply(
                self.space, profile, kind, r["id"], r["revision"], text
            )

        row = self.send("Позовите администратора")
        r = event(row, "admin", "send", "Проверяю")
        r = event(r, "admin", "close")
        r = event(r, "anna", "reopen")
        r = event(r, "anna", "send", "Ещё не решено")
        self.assertEqual(
            (r["id"], r["status"], r["route"]), (row["id"], "open", "admin")
        )
        self.assertIn("Проверяю", [m["text"] for m in r["messages"]])

    def test_request_ceiling_atomic(self):
        from concurrent.futures import ThreadPoolExecutor

        with (
            patch.dict(os.environ, {"DAILY_REQUESTS": "1"}),
            ThreadPoolExecutor(2) as pool,
        ):
            rows = list(pool.map(self.send, ["Что такое ТФ?", "Что такое ТД?"]))
        states = [self.state(r) for r in rows]
        self.assertCountEqual([s["alert"] for s in states], ["request_limit", None])
        self.assertTrue(all(s["reserved"] == 0 and s["finished"] for s in states))

    def test_token_downgrade_and_limit(self):
        with patch.dict(
            os.environ, {"DAILY_TOKENS": "1000", "SUPPORT_MODEL": "gateway"}
        ):
            cheap = self.send("Почему следующий курс не открывается?")
        s = self.state(cheap)
        self.assertEqual(
            (s["mode"], s["alert"], s["applied_route"]),
            ("portable", "token_downgrade", "answer"),
        )
        self.assertGreater(s["tokens"], 0)
        with (
            patch.dict(os.environ, {"DAILY_TOKENS": "1"}),
            patch.object(triage, "analyze") as run,
        ):
            blocked = self.send("Что такое ТД?")
            run.assert_not_called()
        s = self.state(blocked)
        self.assertEqual(
            (s["alert"], s["applied_route"], s["reserved"]), ("token_limit", "admin", 0)
        )

    def test_service_timeout_persisted(self):
        with (
            patch.dict(
                os.environ,
                {
                    "SUPPORT_MODEL": "gateway",
                    "SUPPORT_TOOL": "0",
                    "SUPPORT_CACHE": "0",
                    "DAILY_TOKENS": "150000",
                },
            ),
            patch.object(baseline, "gateway", side_effect=TimeoutError()) as api,
        ):
            row = self.send("Что такое ТФ?")
            self.assertEqual(api.call_count, 2)
            self.assertEqual(self.state(row)["applied_route"], "admin")
        self.assertEqual(row["status"], "open")
        with self.db.connect() as db:
            calls = db.execute(
                "SELECT state FROM triage_log WHERE request_id=%s AND component LIKE 'model-%%'",
                (row["request_id"],),
            ).fetchall()
            self.assertEqual([x["state"] for x in calls], ["TimeoutError"] * 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
