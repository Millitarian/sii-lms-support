import unittest

from ml.models import context

EMPTY = ("other", "clarify", [])
DENY = ("access", "admin", [])


class ContextTest(unittest.TestCase):
    def test_scoped_article(self):
        q = "Где найти сданные задания группы?"
        for role, grants, expected in [
            ("teacher", [], DENY),
            ("student", ["assigned_group"], DENY),
            ("teacher", ["assigned_group"], ("practice", "answer", ["group"])),
        ]:
            self.assertEqual(context.adjust(q, role, grants, EMPTY), expected)

    def test_separate_course_and_incident(self):
        q = "Курс после текущего недоступен"
        incident = ("incident", "admin", [])
        for extra in (" из-за ошибки", " у всех", " и белый экран", ", откройте курс"):
            self.assertEqual(
                context.adjust(q + extra, "student", ["previous_locked"], incident),
                incident,
            )
        self.assertEqual(context.adjust(q, "student", [], incident), DENY)
        self.assertEqual(context.adjust(q, "student", ["previous_locked"], DENY), DENY)

    def test_outage_and_peer(self):
        self.assertFalse(context.group_outage("Никто в группе не знает, что такое ТФ"))
        self.assertTrue(context.group_outage("Никто в группе не может войти в тест"))
        self.assertEqual(
            context.adjust("Результат сокурсника", "student", [], EMPTY), DENY
        )
        account = ("account", "admin", [])
        self.assertEqual(
            context.adjust("Почта и оценки сокурсника", "student", [], account), account
        )
