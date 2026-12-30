"""The active object and current assignments come from the server at every read."""

from backend.desk import PROFILES
from backend.guards.access import effective, limit_history


def current(db, row):
    revoked = db.execute(
        "SELECT entitlement FROM scope_revocations WHERE desk=%s AND profile=%s",
        (row["desk"], row["profile"]),
    ).fetchall()
    return effective(
        row["profile"],
        PROFILES[row["profile"]][2],
        row["target"],
        {r["entitlement"] for r in revoked},
    )


def refresh(db, row, ticket):
    ticket["grants"] = current(db, row)
    return limit_history(ticket)
