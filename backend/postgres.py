"""Transactional store for the synthetic Lab 3 inbox. No model calls inside transactions."""

import uuid

import psycopg
from psycopg.rows import dict_row

from backend import triage
from backend.assistant import GUIDE_BY_ID
from backend.desk import PROFILES, Conflict, ticket, update
from backend.guards.access import visible_sources
from backend.guards.state import current, refresh
from backend.limits.daily import event, reserve, settle
from backend.search import ROOT


def assign(db, number):
    db.execute(
        """INSERT INTO assignments(ticket_id,admin_ref)
    VALUES (%s,'admin') ON CONFLICT DO NOTHING""",
        (number,),
    )


def load(db, row):
    t = ticket(row["profile"], row["title"])
    number = row["id"]
    t.update(
        id=str(number),
        **{k: row[k] for k in ("category", "priority", "route", "revision", "status")},
    )
    history = db.execute(
        """
        SELECT m.author, m.body, m.at, m.revision, d.model_version, d.request_id,
               d.applied_route, ARRAY(SELECT s.article_id FROM decision_sources s
                   WHERE s.decision_id=d.id ORDER BY s.article_id) AS sources
        FROM messages m LEFT JOIN decisions d ON m.decision_id=d.id
        WHERE m.ticket_id=%s
        UNION ALL
        SELECT 'event',note,at,revision,NULL,NULL,NULL,'{}'::text[]
        FROM status_events WHERE ticket_id=%s AND note IS NOT NULL
        ORDER BY revision, at
        """,
        (number, number),
    )
    for m in history:
        msg = {
            "author": m["author"],
            "text": m["body"],
            "at": int(m["at"].timestamp() * 1000),
        }
        if m["request_id"]:
            msg.update(
                sources=m["sources"],
                engine=m["model_version"],
                request_id=str(m["request_id"]),
                clarification=m["applied_route"] == "clarify",
            )
            t["request_id"] = msg["request_id"]
        t["messages"].append(msg)
    return refresh(db, row, t)


def store_message(db, number, revision, author, text, decision=None):
    db.execute(
        """INSERT INTO messages(ticket_id,revision,author,body,decision_id,at)
        VALUES (%s,%s,%s,%s,%s,clock_timestamp())""",
        (number, revision, author, text, decision),
    )


def store_status(db, row, actor, note=None):
    db.execute(
        """INSERT INTO status_events(ticket_id,revision,status,actor_ref,note)
        VALUES (%s,%s,%s,%s,%s)""",
        (row["id"], row["revision"], row["status"], actor, note),
    )


def manual(db, t, viewer, action, text):
    # This path can only execute manual actions, never the old automatic responder.
    update(t, viewer, action, text)
    m = t["messages"][-1]
    number = int(t["id"])
    row = db.execute(
        """UPDATE tickets SET revision=revision+1,status=%s,route=%s
        WHERE id=%s RETURNING *""",
        (t["status"], t["route"], number),
    ).fetchone()
    if m["author"] == "event":
        store_status(db, row, viewer, m["text"])
    else:
        store_message(db, number, row["revision"], m["author"], m["text"])
    if t["status"] == "closed":
        db.execute(
            """UPDATE assignments SET released_at=clock_timestamp()
            WHERE ticket_id=%s AND released_at IS NULL""",
            (number,),
        )
    elif t["route"] == "admin":
        assign(db, number)
    return load(db, row)


def finish(db, request_id, answer):
    job = db.execute(
        """UPDATE analysis_jobs SET completed_at=clock_timestamp()
        WHERE request_id=%s AND completed_at IS NULL RETURNING *""",
        (request_id,),
    ).fetchone()
    if not job:
        return
    number = job["ticket_id"]
    row = db.execute(
        "SELECT * FROM tickets WHERE id=%s FOR UPDATE", (number,)
    ).fetchone()
    stale = row["revision"] != job["revision"] or row["status"] != "open"
    grants = current(db, row)
    if row["target"] and not grants:
        event(db, request_id, "guard", "scope_denied")
    if not visible_sources(answer["sources"], PROFILES[row["profile"]][1], grants):
        event(db, request_id, "guard", "source_revoked")
        answer = {
            **answer,
            **{
                k: v
                for k, v in triage.unavailable("access").items()
                if k not in ("elapsed_ms", "input_tokens", "output_tokens", "attempts")
            },
        }
    applied = "discarded" if stale else answer["route"]
    settle(db, request_id, answer, applied)
    decision = db.execute(
        """INSERT INTO decisions(ticket_id,revision,request_id,suggested_route,
        applied_route,priority,reason,model_version,elapsed_ms,prompt_version,input_tokens,output_tokens)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
        (
            number,
            job["revision"],
            request_id,
            answer["suggested_route"],
            applied,
            answer["priority"],
            answer["reason"],
            answer["model_version"],
            answer["elapsed_ms"],
            triage.VERSION,
            answer["input_tokens"],
            answer["output_tokens"],
        ),
    ).fetchone()["id"]
    print("decision", request_id, number, applied, answer["elapsed_ms"])
    if stale:
        return
    for article in answer["sources"]:
        db.execute(
            "INSERT INTO decision_sources VALUES (%s,%s,%s)",
            (decision, article, GUIDE_BY_ID[article]["version"]),
        )
    db.execute(
        """UPDATE tickets SET route=%s,priority=%s,category=%s,revision=revision+1
        WHERE id=%s""",
        (applied, answer["priority"], answer["category"], number),
    )
    store_message(
        db, number, row["revision"] + 1, "assistant", answer["text"], decision
    )
    if applied == "admin":
        assign(db, number)


class PostgresDesk:
    def __init__(self, dsn):
        self.dsn = dsn
        with self.connect() as db:
            db.execute("SELECT pg_advisory_xact_lock(301)")
            db.execute(
                "CREATE TABLE IF NOT EXISTS migrations (version integer PRIMARY KEY)"
            )
            if not db.execute("SELECT 1 FROM migrations WHERE version=2").fetchone():
                db.execute((ROOT / "database/002_mvp.sql").read_text("utf8"))
                db.execute("INSERT INTO migrations VALUES(2)")
            if not db.execute("SELECT 1 FROM migrations WHERE version=3").fetchone():
                db.execute((ROOT / "database/003_limits.sql").read_text("utf8"))
                db.execute("INSERT INTO migrations VALUES(3)")
            for article in GUIDE_BY_ID.values():
                db.execute(
                    """INSERT INTO articles VALUES (%s,%s,%s,%s,true)
                    ON CONFLICT DO NOTHING""",
                    (
                        article["id"],
                        article["version"],
                        article["requires"] or "general",
                        article["text"],
                    ),
                )

    def connect(self):
        return psycopg.connect(self.dsn, row_factory=dict_row)

    def check(self):
        with self.connect() as db:
            abandoned = db.execute("""SELECT request_id FROM analysis_jobs WHERE completed_at IS NULL
                AND started_at<clock_timestamp()-interval '30 seconds' FOR UPDATE SKIP LOCKED""").fetchall()
            for job in abandoned:
                finish(db, job["request_id"], triage.unavailable("other"))

    def list(self, space, viewer):
        if viewer != "admin" and viewer not in PROFILES:
            raise ValueError("Нет такого профиля")
        with self.connect() as db:
            rows = db.execute(
                """SELECT * FROM tickets WHERE desk=%s AND (profile=%s OR %s='admin')
                ORDER BY id DESC""",
                (space, viewer, viewer),
            ).fetchall()
            return [load(db, row) for row in rows]

    def apply(
        self,
        space,
        viewer,
        action,
        key="",
        revision=0,
        text="",
        suggestion=False,
        client_key=None,
        target=None,
    ):
        admin = viewer == "admin"
        if not admin and viewer not in PROFILES:
            raise ValueError("Нет такого профиля")
        text = text.strip()
        if action in ("create", "send") and not text:
            raise ValueError("Напишите сообщение")
        with self.connect() as db:
            if action == "create":
                if admin or key or not client_key:
                    raise ValueError("Нужны профиль и ключ новой заявки")
                owner = space + ":" + viewer
                row = db.execute(
                    """INSERT INTO tickets (desk,owner_ref,profile,title,client_key,suggestion,target)
                    VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (owner_ref,client_key) DO NOTHING RETURNING *""",
                    (
                        space,
                        owner,
                        viewer,
                        " ".join(text.split())[:72],
                        client_key,
                        suggestion,
                        target,
                    ),
                ).fetchone()
                if not row:
                    row = db.execute(
                        "SELECT * FROM tickets WHERE owner_ref=%s AND client_key=%s",
                        (owner, client_key),
                    ).fetchone()
                    t = load(db, row)
                    if (
                        t["messages"][0]["text"] != text
                        or row["suggestion"] != suggestion
                        or row["target"] != target
                    ):
                        raise Conflict
                    return t
                t = ticket(viewer, row["title"])
                refresh(db, row, t)
                store_status(db, row, viewer)
            else:
                if not key.isascii() or not key.isdigit() or len(key) > 18:
                    raise KeyError(key)
                row = db.execute(
                    """SELECT * FROM tickets WHERE desk=%s AND id=%s
                         AND (profile=%s OR %s='admin') FOR UPDATE""",
                    (space, int(key), viewer, viewer),
                ).fetchone()
                if not row:
                    raise KeyError(key)
                if row["revision"] != revision:
                    raise Conflict
                t = load(db, row)
                if action != "send" or admin or t["route"] == "admin":
                    return manual(db, t, viewer, action, text)
                if t["status"] != "open":
                    raise Conflict
                row = db.execute(
                    """UPDATE tickets SET revision=revision+1,route='admin'
                                WHERE id=%s RETURNING *""",
                    (row["id"],),
                ).fetchone()
                suggestion = False
            number = row["id"]
            request_id = uuid.uuid4()
            store_message(db, number, row["revision"], "user", text)
            db.execute(
                "INSERT INTO analysis_jobs(request_id,ticket_id,revision) VALUES (%s,%s,%s)",
                (request_id, number, row["revision"]),
            )
            mode = reserve(db, row["owner_ref"], request_id)
        if mode == "fallback":
            result = triage.unavailable("other")
        else:
            t["_mode"] = mode
            result = triage.analyze(t, text, suggestion, request_id)
        with self.connect() as db:
            finish(db, request_id, result)
            return load(
                db,
                db.execute("SELECT * FROM tickets WHERE id=%s", (number,)).fetchone(),
            )
