"""Run inside demo with stdlib, without host access to private services."""

import json
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4


def call(host, path, body=None):
    request = Request(
        f"http://{host}:8080{path}",
        data=json.dumps(body).encode() if body else None,
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=7) as r:
        return json.load(r)


a = call("facts", "/internal/v1/facts/14")
b = call("facts", "/internal/v1/facts/17")
assert a["role"] == b["role"] == "teacher"
assert "assigned_group" in a["grants"] and not b["grants"]
payload = {
    "request_id": str(uuid4()),
    "revision": 1,
    "role": a["role"],
    "message": "Как проверить практики этой группы?",
    "facts": a["facts"],
    "history": [],
    "evidence": [],
    "clarifications_used": 0,
}
path = "/internal/v1/triage"


def expect_error(body, code):
    try:
        call("triage", path, body)
    except HTTPError as e:
        assert e.code == code, e.code
    else:
        raise AssertionError(f"Expected {code}")


if "--failure" in sys.argv:
    expect_error(payload, 503)
    print("Unavailable inference -> 503, no fabricated answer")
else:
    out = call("triage", path, payload)
    assert out["request_id"] == payload["request_id"] and out["revision"] == 1
    assert out["suggested_route"] == "admin" and out["priority"] == "unknown"
    assert out["sources"] == [] and out["draft"] is None
    expect_error({**payload, "status": "closed"}, 422)
    expect_error({**payload, "clarifications_used": 2}, 422)
    expect_error({**payload, "history": ["x" * 2001]}, 422)
    expect_error(
        {**payload, "evidence": [{"id": "draft", "version": 0, "text": "x"}]}, 422
    )
    print(
        "Facts 14/17, stub contract, invalid status, revision of article and clarification limit OK"
    )
