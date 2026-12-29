"""Exercise the actual ticket service with synthetic adapter facts in a disposable DB."""

import json
import os
import time
import uuid
from pathlib import Path
from unittest.mock import patch

from collect import V1, case

from backend import triage
from backend.postgres import PostgresDesk


def run():
    db = PostgresDesk(os.environ["EVAL_DSN"])
    space = uuid.uuid4().hex
    profiles = {"student": "anna", "teacher": "ivan", "editor": "maria"}
    results = []
    real = triage.analyze
    for sample in json.loads(V1.read_text("utf8")):
        inputs = sample["input"]
        profile = profiles[inputs["role"]]

        def from_adapter(ticket, text, suggestion, request_id, inp=inputs):
            return real(case(inp), text, suggestion, request_id)

        started = time.monotonic()
        # Only the LMS state and conversation prefix are fixtures. The model
        # and both database transactions are real. No expected label goes in.
        with patch.object(triage, "analyze", from_adapter):
            row = db.apply(
                space,
                profile,
                "create",
                text=inputs["message"],
                client_key=uuid.uuid4(),
            )
        elapsed = round((time.monotonic() - started) * 1000)
        with db.connect() as conn:
            state = conn.execute(
                """SELECT d.applied_route, d.model_version, d.request_id::text AS request_id,
                      d.priority, length(d.reason)>0 AS reason_present, t.status,
                      round(extract(epoch from (a.assigned_at-t.created_at))*1000)::int AS assignment_ms,
                      (SELECT COUNT(*) FROM messages WHERE ticket_id=t.id) AS messages
                      FROM tickets t JOIN decisions d ON t.id=d.ticket_id
                      LEFT JOIN assignments a ON t.id=a.ticket_id WHERE t.id=%s""",
                (int(row["id"]),),
            ).fetchone()
        assert state["request_id"] == row["request_id"]
        results.append({"id": sample["id"], **state, "service_ms": elapsed})
        print(sample["id"], elapsed, flush=True)
        Path("docs/experiments/lab3-journey.json").write_text(
            json.dumps(results, indent=2) + "\n", "utf8", newline="\n"
        )


if __name__ == "__main__":
    run()
