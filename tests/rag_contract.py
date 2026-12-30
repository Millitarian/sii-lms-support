"""Offline guards for optional E5 and Qwen. No live weights, Postgres or gateway needed."""

import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from backend.desk import ticket
from ml.models import baseline, local_rag

QUERY = "Где посмотреть присланные ребятами из этой группы практические работы?"
MATCH = [(0.90, "group"), (0.79, "about")]


@patch.dict(
    os.environ,
    {"SUPPORT_RETRIEVAL": "e5", "SUPPORT_MODEL": "local35", "SUPPORT_CACHE": "0"},
)
class SearchAndDraft(unittest.TestCase):
    def test_scoped_supplement(self):
        for who, expected in (("ivan", ["group"]), ("sofia", []), ("max", [])):
            with patch.object(local_rag, "ranked", return_value=MATCH):
                item, _ = baseline.payload(ticket(who, "x"), QUERY, False)
            self.assertEqual([d["id"] for d in item["evidence"]], expected)

    def test_abstain(self):
        for hits in (
            [],
            [(0.81, "group")],
            [(0.89, "group"), (0.88, "about")],
            [(0.99, "about")],
        ):
            with patch.object(local_rag, "ranked", return_value=hits):
                item, _ = baseline.payload(ticket("ivan", "x"), QUERY, False)
                self.assertEqual(item["evidence"], [])

    def test_unavailable_encoder_preserves_policy(self):
        with patch.object(local_rag, "ranked", side_effect=TimeoutError()):
            stats = {}
            item, policy = baseline.payload(ticket("ivan", "x"), QUERY, False, stats)
            self.assertEqual(stats["outcome"], "offline")
            self.assertEqual(policy[1], "clarify")
            self.assertEqual(item["evidence"], [])

    def test_never_override_mandatory_transfer(self):
        with patch.object(local_rag, "ranked") as rank:
            for msg, extra in [
                ("Нужен администратор", {}),
                ("Восстановить аккаунт", {}),
                ("Сбой на занятии", {}),
                (QUERY, {"reopened": True}),
                (QUERY, {"kb_state": "stale"}),
            ]:
                item, policy = baseline.payload(
                    {**ticket("ivan", "x"), **extra}, msg, False
                )
                self.assertEqual(policy[1], "admin")
                self.assertFalse(item["evidence"])
            rank.assert_not_called()

    def test_no_repeat_or_override(self):
        with patch.object(local_rag, "ranked") as rank:
            baseline.payload({**ticket("ivan", "x"), "clarified": True}, QUERY, False)
            baseline.payload(ticket("ivan", "x"), QUERY, True)
            baseline.payload(
                ticket("ivan", "x"), "Как проверить практики этой группы?", False
            )
            rank.assert_not_called()

    def test_embedding_validation(self):
        for v in ([0] * 384, [1] * 383, [float("nan")] * 384):
            with (
                patch.object(
                    local_rag, "post", return_value={"data": [{"embedding": v}]}
                ),
                self.assertRaises(ValueError),
            ):
                local_rag.vector("x")

    def test_no_draft_to_user(self):
        draft = "Я изменил вашу оценку на пять."
        obj = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "priority": "normal",
                                "category": "practice",
                                "route": "answer",
                                "draft": draft,
                            }
                        )
                    }
                }
            ],
            "usage": {"prompt_tokens": 120, "completion_tokens": 12},
        }
        with (
            patch.object(local_rag, "ranked", return_value=MATCH),
            patch.object(local_rag, "post", return_value=obj),
            patch.object(baseline, "gateway") as api,
        ):
            r = baseline.analyze(ticket("ivan", "x"), QUERY, False, uuid4())
        self.assertEqual(r["model_version"], local_rag.MODEL)
        self.assertEqual(r["sources"], ["group"])
        self.assertEqual(r["text"], baseline.GUIDE_BY_ID["group"]["text"])
        self.assertEqual(r["proposal"]["draft"], draft)
        self.assertEqual(r["input_tokens"], 120)
        api.assert_not_called()

    def test_qwen_timeout(self):
        with patch.object(local_rag, "post", side_effect=TimeoutError()) as send:
            r = baseline.analyze(ticket("anna", "x"), "Что такое ТД?", False, uuid4())
        self.assertEqual(
            (r["route"], r["priority"], r["sources"]), ("admin", "unknown", [])
        )
        self.assertEqual(send.call_count, 1)

    def test_cannot_invent_source(self):
        with (
            patch.object(
                local_rag,
                "post",
                return_value={
                    "choices": [{"message": {"content": '{"route":"answer"}'}}]
                },
            ),
            self.assertRaises(ValueError),
        ):
            local_rag.propose({"evidence": [], "clarifications_used": 0}, "test")


if __name__ == "__main__":
    unittest.main()
