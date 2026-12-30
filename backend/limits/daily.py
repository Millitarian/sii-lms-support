"""Reserve a conservative upper bound atomically before an external call."""

import os

PORTABLE_RESERVE = 512
GATEWAY_RESERVE = 64000
LOCAL_RESERVE = 2048


def reserve(db, owner, uid):
    mode = os.getenv("SUPPORT_MODEL", "fallback")
    cap = int(os.getenv("DAILY_REQUESTS", "50"))
    tokens = int(os.getenv("DAILY_TOKENS", "150000"))
    db.execute(
        """INSERT INTO daily_usage(owner_ref,day) VALUES(%s,(now() AT TIME ZONE 'UTC')::date)
        ON CONFLICT DO NOTHING""",
        (owner,),
    )
    u = db.execute(
        """SELECT * FROM daily_usage WHERE owner_ref=%s AND day=(now() AT TIME ZONE 'UTC')::date FOR UPDATE""",
        (owner,),
    ).fetchone()
    left = tokens - u["tokens"] - u["reserved"]
    alert = None
    hold = GATEWAY_RESERVE if mode == "gateway" else PORTABLE_RESERVE
    if mode == "local35":
        hold = LOCAL_RESERVE
    if u["requests"] >= cap:
        mode, hold, alert = "fallback", 0, "request_limit"
    elif (
        mode == "gateway"
        and hold > left >= PORTABLE_RESERVE
        and os.getenv("ALLOW_PORTABLE", "1") == "1"
    ):
        mode, hold, alert = "portable", PORTABLE_RESERVE, "token_downgrade"
    elif hold > left:
        mode, hold, alert = "fallback", 0, "token_limit"
    if mode == "fallback":
        hold = 0
    db.execute(
        "UPDATE daily_usage SET requests=requests+1,reserved=reserved+%s WHERE owner_ref=%s AND day=%s",
        (hold, owner, u["day"]),
    )
    db.execute(
        "INSERT INTO request_budget(request_id,owner_ref,day,mode,hold,alert) VALUES(%s,%s,%s,%s,%s,%s)",
        (uid, owner, u["day"], mode, hold, alert),
    )
    if alert:
        event(db, uid, "quota", alert)
        print("ALERT", alert, uid, flush=True)
    return mode


def event(db, uid, component, state, ms=0, tokens=0):
    db.execute(
        "INSERT INTO triage_log(request_id,component,state,duration_ms,tokens) VALUES(%s,%s,%s,%s,%s)",
        (uid, component, state, ms, tokens),
    )


def settle(db, uid, answer, route):
    b = db.execute(
        "UPDATE request_budget SET finished=true WHERE request_id=%s AND NOT finished RETURNING *",
        (uid,),
    ).fetchone()
    actual = (answer["input_tokens"] or 0) + (answer["output_tokens"] or 0)
    if b:
        # Keep the allowance charged if a provider timed out without usage.
        charged = (
            max(actual, b["hold"])
            if answer["suggested_route"] == "unavailable"
            else actual
        )
        db.execute(
            """UPDATE daily_usage SET reserved=reserved-%s,tokens=tokens+%s
           WHERE owner_ref=%s AND day=%s""",
            (b["hold"], charged, b["owner_ref"], b["day"]),
        )
    for a in answer.get("attempts", []):
        event(
            db,
            uid,
            a.get("step", "model") + "-" + str(a["attempt"]),
            a["outcome"],
            a["ms"],
            a["input"] + a["output"],
        )
    event(db, uid, "service", route, answer["elapsed_ms"], actual)
