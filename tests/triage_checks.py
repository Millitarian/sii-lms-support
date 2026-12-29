"""Run in the API environment, without a network or model key."""

import os
import unittest
import uuid
from unittest.mock import patch

from backend.desk import ticket
from ml.models.baseline import Proposal, analyze, decide, payload, reply_text


def proposal(route="answer", sources=None, draft="Откройте статью."):
    return Proposal.model_validate(
        {
            "category": "learning",
            "priority": "normal",
            "reason": "Проверка",
            "suggested_route": route,
            "draft": draft,
            "sources": sources or [],
        }
    )


class GuardChecks(unittest.TestCase):
    def setUp(self):
        self.sender = ticket("anna", "Test")
        self.question = "Почему следующий курс не открывается?"
        self.item, self.policy = payload(self.sender, self.question, False)

    def test_scoped_context(self):
        self.assertIn("17 из 18", self.item["facts"])
        self.assertNotIn("Работа получена", self.item["facts"])
        self.assertNotIn("grants", self.item)
        self.assertEqual(["order"], [d["id"] for d in self.item["evidence"]])
        other, rules = payload(ticket("max", "Test"), self.question, False)
        self.assertFalse(other["evidence"])
        self.assertFalse(other["facts"])
        self.assertEqual("admin", rules[1])

    def test_exact_version_required(self):
        for sources in (
            [],
            [{"id": "order", "version": 2}],
            [{"id": "draft", "version": 1}],
        ):
            self.assertEqual(
                "admin", decide(self.item, self.policy, proposal(sources=sources))[0]
            )
        ok = proposal(sources=[{"id": "order", "version": 1}])
        self.assertEqual(
            ("answer", "access", ["order"]), decide(self.item, self.policy, ok)[:3]
        )

    def test_progress_does_not_guarantee_access(self):
        body = reply_text(
            self.item, "answer", "access", ["order"], "Курс откроется автоматически."
        )
        self.assertIn("17 из 18", body)
        self.assertIn("проверьте доступ", body)
        self.assertNotIn("автоматически", body)

    def test_one_question_only(self):
        initial = "Не получается загрузить"
        item, policy = payload(self.sender, initial, False)
        self.assertEqual("", item["facts"])
        self.assertEqual([], item["evidence"])
        q = proposal("clarify", draft="Что вы видите на экране?")
        self.assertEqual("clarify", decide(item, policy, q)[0])
        self.sender["route"] = "clarify"
        self.sender["messages"] = [
            {"text": initial, "author": "user"},
            {"text": q.draft, "author": "assistant", "clarification": True},
        ]
        again, rules = payload(self.sender, "Не знаю", False)
        self.assertEqual("admin", decide(again, rules, q)[0])

    def test_account_and_suggestion_require_admin(self):
        for text, idea in [
            ("Как восстановить аккаунт?", False),
            ("Что такое ТФ?", True),
        ]:
            data, policy = payload(self.sender, text, idea)
            self.assertEqual(
                "admin",
                decide(data, policy, proposal("clarify", draft="Что уточнить?"))[0],
            )

    def test_editor_rights(self):
        text = "Когда обучающиеся увидят новую редакцию?"
        for name, expected in [("maria", ["draft"]), ("anna", [])]:
            data, _ = payload(ticket(name, "Test"), text, False)
            self.assertEqual(expected, [d["id"] for d in data["evidence"]])

    @patch.dict("os.environ", {"SUPPORT_MODEL": "gateway", "SUPPORT_TOOL": "0"})
    @patch("ml.models.baseline.gateway", side_effect=TimeoutError())
    def test_timeout(self, mock):
        from ml.tracing.spans import dashboard

        uid = str(uuid.uuid4())
        result = analyze(self.sender, self.question, False, uid)
        trace = dashboard(uid)
        self.assertIn("попытка 1", trace)
        self.assertIn("попытка 2", trace)
        self.assertIn("prompt_version", trace)
        self.assertEqual(mock.call_count, 2)
        self.assertEqual(
            ("admin", "unavailable", []),
            (result["route"], result["suggested_route"], result["sources"]),
        )


@unittest.skipUnless(os.getenv("SUPPORT_DB"), "requires a test PostgreSQL")
class StorageChecks(unittest.TestCase):
    def test_staff_reply_wins_while_model_runs(self):
        from backend.postgres import PostgresDesk

        desk = PostgresDesk(os.environ["SUPPORT_DB"])
        space = uuid.uuid4().hex

        def intervene(t, text, suggestion, request_id):
            # A second connection must see the question before the model returns.
            (pending,) = desk.list(space, "admin")
            self.assertEqual(pending["messages"][0]["text"], text)
            desk.apply(
                space, "admin", "send", pending["id"], pending["revision"], "Проверяю."
            )
            return {
                "model_version": "test",
                "suggested_route": "answer",
                "route": "answer",
                "category": "learning",
                "priority": "normal",
                "reason": "test",
                "text": "late",
                "sources": [],
                "elapsed_ms": 10,
                "input_tokens": 10,
                "output_tokens": 5,
            }

        with patch("backend.triage.analyze", side_effect=intervene):
            row = desk.apply(
                space, "anna", "create", text="Что такое ТФ?", client_key=uuid.uuid4()
            )
        self.assertEqual(["user", "admin"], [m["author"] for m in row["messages"]])
        self.assertEqual(row["route"], "admin")
        with desk.connect() as db:
            result = db.execute(
                "SELECT applied_route FROM decisions WHERE ticket_id=%s",
                (int(row["id"]),),
            ).fetchone()
            self.assertEqual("discarded", result["applied_route"])


if __name__ == "__main__":
    unittest.main()
