"""Check idea handoff and persistence after real close/reopen events via HTTP."""

import json
import uuid
from pathlib import Path

from mvp_smoke import api


def main():
    profiles = {"student": "anna", "editor": "maria", "teacher": "ivan"}
    cases = json.loads(Path("docs/quality/golden-dataset/v1.json").read_text("utf8"))
    results = []
    for case in cases:
        inp = case["input"]
        idea = case["expected"]["category"] == "feedback"
        if not (idea or inp["reopened"]):
            continue
        actor = profiles[inp["role"]]
        text = (
            inp["message"] if idea else "Нужна помощь администратора. " + inp["facts"]
        )
        row = api(
            {
                "action": "create",
                "text": text,
                "client_key": str(uuid.uuid4()),
                "suggestion": idea,
            },
            actor,
        )
        uid = row["request_id"]
        key = row["id"]
        assert row["route"] == "admin" and row["messages"][-1]["engine"] != "fallback"

        def change(row, who, action, message=""):
            return api(
                {
                    "action": action,
                    "key": row["id"],
                    "revision": row["revision"],
                    "text": message,
                },
                who,
            )

        if idea:
            assert row["category"] == "feedback"
        else:
            row = change(row, "admin", "send", inp["history"][0])
            row = change(row, "admin", "close")
            assert row["status"] == "closed"
            row = change(row, actor, "reopen")
            row = change(row, actor, "send", inp["message"])
        found = next(t for t in api(viewer="admin")["tickets"] if t["id"] == key)
        assert found["request_id"] == uid
        assert found["status"] == "open" and found["route"] == "admin"
        messages = found["messages"]
        assert [m["text"] for m in messages if m["author"] in ("user", "admin")] == (
            [text] if idea else [text, *inp["history"], inp["message"]]
        )
        assert sum(m["author"] == "event" for m in messages) == (0 if idea else 2)
        assert sum(m["author"] == "assistant" for m in messages) == 1
        results.append(
            {
                "case": case["id"],
                "ticket": key,
                "request_id": uid,
                "messages": len(messages),
                "priority": found["priority"],
                "category": found["category"],
                "revision": found["revision"],
            }
        )
    assert len(results) == 6
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
