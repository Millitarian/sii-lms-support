"""Check ticket v1 and the local recommendation contract via real HTTP."""

import json
import os
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

root = os.getenv("MVP_URL", "http://127.0.0.1:8084")
base = "/api/v1/tickets"
scope = uuid.uuid4().hex


def api(path, data=None, viewer="anna", status=200):
    req = Request(
        root + path,
        data=None if data is None else json.dumps(data).encode(),
        headers={
            "Content-Type": "application/json",
            "Cookie": f"session={scope}.{viewer}",
        },
    )
    try:
        with urlopen(req, timeout=25) as response:
            assert response.status == status
            if path.startswith("/traces"):
                return response.read().decode()
            return json.load(response)
    except HTTPError as exc:
        if exc.code != status:
            raise


def main():
    key = str(uuid.uuid4())
    post = {"message": "Что такое ТФ?", "client_key": key}
    row = api(base, post)
    assert row["messages"][-1]["sources"] == [{"id": "functions", "version": 1}]
    assert row == api(base, post)
    target = base + "/" + str(row["id"])
    assert row == api(target)
    api(target, viewer="max", status=404)
    take = {"action": "take", "revision": row["revision"]}
    api(target, take, status=403)
    taken = api(target, take, "admin")
    assert taken["assigned"]
    api(target, take, "admin", 409)
    done = api(target, {"action": "close", "revision": taken["revision"]}, "admin")
    assert done["status"] == "closed" and api(base + "?status=closed") == [done]
    uid = str(uuid.uuid4())
    doc = next(
        d
        for d in json.loads(Path("data/guide.json").read_text("utf8"))
        if d["id"] == "functions"
    )
    msg = {
        "request_id": uid,
        "revision": 1,
        "message": "Что такое ТФ?",
        "role": "student",
        "history": [],
        "facts": "",
        "clarifications_used": 0,
        "evidence": [{k: doc[k] for k in ("id", "version", "text")}],
    }
    api("/internal/v1/triage", {**msg, "role": "admin"}, status=422)
    api(
        "/internal/v1/triage",
        {**msg, "evidence": [{**msg["evidence"][0], "text": "подмена"}]},
        status=422,
    )
    proposal = api("/internal/v1/triage", msg)
    assert proposal["request_id"] == uid and proposal["suggested_route"] == "answer"
    page = api("/traces?request_id=" + uid)
    assert uid in page and "Что такое ТФ" in page and "functions" in page
    assert "prompt_version" in page and "Bearer " not in page
    print("PASS /api/v1/tickets, /internal/v1/triage, /traces", uid)


if __name__ == "__main__":
    main()
