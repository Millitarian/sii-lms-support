"""Exercise synthetic ticket persistence, isolation and replay against Lab 3."""

import json
import os
import uuid
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = os.getenv("MVP_URL", "http://127.0.0.1:8084")
SPACE = uuid.uuid4().hex


def api(data=None, viewer="anna", space=SPACE, status=200):
    path = "/api/desk"
    if data is None:
        path += "?viewer=" + viewer
    req = Request(
        BASE + path,
        data=json.dumps({**data, "viewer": viewer}).encode()
        if data is not None
        else None,
        headers={"X-Demo-Desk": space, "Content-Type": "application/json"},
    )
    try:
        with urlopen(req, timeout=16) as r:
            assert r.status == status
            return json.load(r)
    except HTTPError as exc:
        if exc.code != status:
            raise
        return None


def main():
    before = api()
    assert before["tickets"] == []
    key = str(uuid.uuid4())
    post = {
        "action": "create",
        "client_key": key,
        "text": "Почему следующий курс не открывается?",
    }
    row = api(post)
    print("ticket", row["id"], row["route"], row["category"], row["request_id"])
    assert row["status"] == "open" and len(row["messages"]) == 2
    assert row == api(post)
    api({**post, "text": "Другое обращение"}, status=409)
    assert api(viewer="max")["tickets"] == []
    assert api(viewer="admin", space=uuid.uuid4().hex)["tickets"] == []
    assert len(api(viewer="admin")["tickets"]) == 1
    confirm = {"key": row["id"], "revision": row["revision"], "action": "confirm"}
    api(confirm, viewer="max", status=404)
    if before["engine"] == "fallback":
        assert row["route"] == "admin"
        assert row["messages"][-1]["engine"] == "fallback"
        api(confirm, status=400)
    else:
        reply = row["messages"][-1]
        assert (
            reply["engine"] in ("gateway", "SmolLM2-135M-Instruct-Q8_0")
            and row["route"] == "answer"
        )
        assert "17 из 18" in reply["text"] and "проверьте доступ" in reply["text"]
        assert "Доступ к следующему курсу" in {link["title"] for link in reply["links"]}
        assert api(confirm)["status"] == "closed"
        api(confirm, status=409)
    print("PASS", before["engine"])


if __name__ == "__main__":
    main()
