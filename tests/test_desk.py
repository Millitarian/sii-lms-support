import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.assistant import GUIDE_BY_ID
from backend.desk import EXAMPLES, Conflict, Desk
from backend.search import allowed


@patch("backend.assistant.USE_MODEL", False)
class DeskTests(unittest.TestCase):
    def setUp(self):
        self.desk = Desk()
        self.addCleanup(self.desk.db.close)

    def test_examples_are_separate_from_mutable_tickets(self):
        rows = self.desk.list("a", "admin")
        self.assertEqual(len(rows), 18)
        for t in rows:
            self.assertIn(t["status"], ("open", "closed"))
            self.assertEqual(t["role"], EXAMPLES[t["id"]]["role"])
            for source in t["messages"][1]["sources"]:
                self.assertTrue(allowed(GUIDE_BY_ID[source], t["role"], t["grants"]))
        self.desk.apply("a", "admin", "close", "10", 1)
        self.assertEqual(self.desk.list("b", "admin")[0]["status"], "open")

    def test_dialogue(self):
        row = self.desk.apply("a", "anna", "create", text="Что такое ТФ?")
        self.assertEqual(row["messages"][-1]["sources"], ["functions"])
        row = self.desk.apply("a", "anna", "send", row["id"], 1, "А ТД?")
        self.assertEqual(row["messages"][-1]["sources"], ["actions"])
        row = self.desk.apply("a", "anna", "send", row["id"], 2, "Можно короче?")
        self.assertEqual(row["messages"][-1]["sources"], ["actions"])
        row = self.desk.apply("a", "anna", "escalate", row["id"], 3)
        row = self.desk.apply("a", "admin", "send", row["id"], 4, "Подскажите курс.")
        row = self.desk.apply("a", "anna", "send", row["id"], 5, "Электросети")
        self.assertEqual(
            [m["author"] for m in row["messages"][-3:]], ["event", "admin", "user"]
        )

    def test_single_question(self):
        row = self.desk.apply("a", "anna", "create", text="Не получается")
        self.assertEqual(row["route"], "clarify")
        row = self.desk.apply("a", "anna", "send", row["id"], 1, "На странице")
        self.assertEqual(row["route"], "admin")
        self.assertEqual(sum(bool(m.get("clarification")) for m in row["messages"]), 1)

    def test_profiles(self):
        q = "Я редактор, как опубликовать черновик?"
        admin = self.desk.apply("a", "maria", "create", text=q)
        self.assertEqual(admin["messages"][-1]["sources"], ["draft"])
        self.assertNotIn(admin["id"], [t["id"] for t in self.desk.list("a", "anna")])
        with self.assertRaises(KeyError):
            self.desk.apply("a", "anna", "close", admin["id"], 1)
        denied = self.desk.apply("a", "anna", "create", text=q)
        self.assertEqual(denied["route"], "admin")
        self.assertEqual(denied["messages"][-1]["sources"], [])

    def test_forwarding(self):
        for question, topic in [
            ("Восстановите мой аккаунт", "account"),
            ("Предлагаю изменить поиск", "feedback"),
            ("Не работает тест", "incident"),
            ("Дайте доступ", "access"),
        ]:
            t = self.desk.apply("a", "anna", "create", text=question)
            self.assertEqual((t["route"], t["category"]), ("admin", topic))
        t = self.desk.apply(
            "a", "anna", "create", text="Календарь на главной", suggestion=True
        )
        self.assertEqual(t["category"], "feedback")
        t = self.desk.apply(
            "a", "ivan", "create", text="Вся группа не может открыть тест"
        )
        self.assertEqual((t["route"], t["priority"]), ("admin", "high"))

    def test_status_and_conflicts(self):
        with self.assertRaises(ValueError):
            self.desk.apply("a", "anna", "create", text="  ")
        row = self.desk.apply("a", "admin", "close", "03", 1)
        self.assertEqual(row["status"], "closed")
        with self.assertRaises(Conflict):
            self.desk.apply("a", "anna", "send", "03", 2, "Ещё вопрос")
        with self.assertRaises(Conflict):
            self.desk.apply("a", "admin", "reopen", "03", 1)
        row = self.desk.apply("a", "anna", "reopen", "03", 2)
        self.assertEqual(row["status"], "open")
        self.assertEqual(row["route"], "admin")
        self.assertEqual(len(row["messages"]), 4)

    def test_confirmation_is_distinct_from_manual_closure(self):
        with self.assertRaises(ValueError):
            self.desk.apply("a", "admin", "confirm", "12", 1)
        row = self.desk.apply("a", "anna", "confirm", "12", 1)
        self.assertEqual(row["status"], "closed")
        self.assertEqual(row["messages"][-1]["action"], "confirm")
        manual = self.desk.apply("a", "admin", "close", "01", 1)
        self.assertEqual(manual["messages"][-1]["action"], "close")

    def test_database_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.sqlite"
            a = Desk(path)
            a.apply("a", "admin", "close", "03", 1)
            a.db.close()
            b = Desk(path)
            try:
                self.assertEqual(b.list("a", "anna")[0]["status"], "closed")
            finally:
                b.db.close()

    def test_model_timeout_hands_off(self):
        with (
            patch("backend.assistant.USE_MODEL", True),
            patch("backend.assistant.model_reply", side_effect=TimeoutError),
        ):
            row = self.desk.apply("a", "ivan", "create", text="Что такое ТД?")
            self.assertEqual(row["route"], "admin")
            self.assertEqual(row["messages"][-1]["engine"], "fallback")
