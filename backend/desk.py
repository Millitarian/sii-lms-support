"""Small isolated workspaces for the two views of the local demonstration."""

import json
import sqlite3
import time
from threading import Lock

from backend.assistant import ACK, CLARIFY, GUIDE_BY_ID, TRANSFER, respond
from backend.search import CASES, read

PROFILES = {
    "anna": ("Анна Морозова", "student", ["previous_locked", "practice_received"]),
    "ivan": ("Иван Орлов", "teacher", ["assigned_group"]),
    "maria": ("Мария Белова", "editor", ["edit_course"]),
    "max": ("Максим Волков", "student", []),
    "sofia": ("Софья Крылова", "teacher", []),
    "alina": ("Алина Васильева", "student", []),
}
EXAMPLES = {c["id"]: c for c in read(CASES)}
OWNERS = {
    "anna": ("01", "03", "07", "12"),
    "ivan": ("10", "13", "14"),
    "maria": ("09", "15", "18"),
    "max": ("05", "06", "08"),
    "sofia": ("04", "17"),
    "alina": ("02", "11", "16"),
}


class Conflict(Exception):
    pass


def now():
    return time.time_ns() // 1_000_000


def ticket(profile, title):
    name, role, grants = PROFILES[profile]
    return {
        "profile": profile,
        "name": name,
        "role": role,
        "grants": grants,
        "title": title,
        "status": "open",
        "route": None,
        "priority": "normal",
        "category": "other",
        "messages": [],
        "revision": 0,
    }


def seed(start):
    rows = []
    order = "10 03 04 09 05 16 06 17 08 14 12 01 07 02 11 13 15 18".split()
    for i, key in enumerate(order):
        case = EXAMPLES[key]
        owner = next(user for user, keys in OWNERS.items() if key in keys)
        row = ticket(owner, case["title"])
        gold = case["expected"]
        article = GUIDE_BY_ID.get(gold["source"])
        when = start - (5 + i * 19) * 60_000
        row.update(
            id=key,
            grants=case["grants"],
            route=gold["route"],
            category=gold["category"],
            priority=gold["priority"],
            revision=1,
        )
        message = ACK.get(row["category"], TRANSFER)
        if article:
            message = article["text"]
        elif row["route"] == "clarify":
            message = CLARIFY
        row["messages"] = [
            {"text": case["message"], "author": "user", "at": when},
            {
                "text": message,
                "author": "assistant",
                "engine": "sample",
                "at": when + 3000,
                "sources": [article["id"]] if article else [],
                "clarification": row["route"] == "clarify",
            },
        ]
        if key in {"02", "11", "13", "15", "18"}:
            row["status"] = "closed"
            row["messages"].append(
                {
                    "author": "event",
                    "text": "Заявитель подтвердил решение и закрыл заявку",
                    "at": when + 90000,
                }
            )
        rows.append(row)
    return rows


def update(row, viewer, action, text="", suggestion=False):
    admin = viewer == "admin"
    history = row["messages"]
    stamp = now()
    if action == "reopen":
        if row["status"] != "closed":
            raise Conflict
        row.update(status="open", route="admin")
        note = (
            "Администратор снова открыл заявку"
            if admin
            else "Заявитель снова открыл заявку"
        )
    elif row["status"] == "closed":
        raise Conflict
    elif action == "confirm" and not admin and row["route"] == "answer":
        row["status"] = "closed"
        note = "Заявитель подтвердил решение и закрыл заявку"
    elif action == "close":
        row["status"] = "closed"
        note = "Администратор закрыл заявку" if admin else "Заявитель закрыл заявку"
    elif action == "take" and admin:
        row["route"] = "admin"
        note = "Администратор принял заявку"
    elif action == "escalate" and not admin and row["route"] != "admin":
        row["route"] = "admin"
        note = "Заявитель передал диалог администратору"
    elif action in {"send", "create"} and text.strip():
        automatic = not admin and row["route"] != "admin"
        if automatic:
            category, route, priority, reply = respond(row, text, suggestion)
            row.update(category=category, route=route, priority=priority)
        else:
            row["route"] = "admin"
        history.append(
            {"author": "admin" if admin else "user", "text": text.strip(), "at": stamp}
        )
        if automatic:
            history.append({**reply, "at": now()})
        return
    else:
        raise ValueError("Недопустимое действие или пустое сообщение")
    history.append({"author": "event", "text": note, "at": stamp, "action": action})


class Desk:
    """One local process. Do not hold the database lock during CPU inference."""

    def __init__(self, path=":memory:", *, max_spaces=None):
        self.max_spaces = max_spaces
        self.lock = Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS desks (id TEXT PRIMARY KEY, body TEXT NOT NULL, changed INTEGER NOT NULL)"
        )

    def read(self, space):
        record = self.db.execute(
            "SELECT body FROM desks WHERE id=?", (space,)
        ).fetchone()
        if record:
            return json.loads(record[0])
        self.db.execute("DELETE FROM desks WHERE changed < ?", (now() - 30 * 86400000,))
        if self.max_spaces is not None:
            # Only the public, disposable in-memory demo evicts old sessions.
            self.db.execute(
                "DELETE FROM desks WHERE id IN "
                "(SELECT id FROM desks ORDER BY changed DESC, rowid DESC LIMIT -1 OFFSET ?)",
                (self.max_spaces - 1,),
            )
        rows = seed(now())
        self.save(space, rows)
        return rows

    def save(self, space, rows):
        body = json.dumps(rows, ensure_ascii=False)
        if self.max_spaces is not None and len(body.encode()) > 512 * 1024:
            raise ValueError("Исчерпан объём истории учебного стенда")
        self.db.execute(
            "INSERT OR REPLACE INTO desks VALUES (?,?,?)",
            (space, body, now()),
        )

    def list(self, space, viewer):
        if viewer != "admin" and viewer not in PROFILES:
            raise ValueError("Нет такого профиля")
        with self.lock, self.db:
            rows = self.read(space)
        return [r for r in rows if viewer == "admin" or r["profile"] == viewer]

    def apply(
        self, space, viewer, action, key="", revision=0, text="", suggestion=False
    ):
        rows = self.list(space, viewer)
        if action == "create":
            if viewer == "admin" or key:
                raise ValueError("Выберите профиль заявителя")
            subject = " ".join(text.split())
            row = ticket(viewer, subject[:72] + "…" if len(subject) > 72 else subject)
        else:
            row = next((r for r in rows if r["id"] == key), None)
            if not row:
                raise KeyError(key)
            if row["revision"] != revision:
                raise Conflict
        update(row, viewer, action, text, suggestion and action == "create")
        with self.lock, self.db:
            current = self.read(space)
            if action == "create":
                if len(current) >= 250:
                    raise ValueError("Учебный инбокс заполнен")
                row["id"] = str(1 + max(int(r["id"]) for r in current))
            elif not any(r["id"] == key and r["revision"] == revision for r in current):
                raise Conflict
            row["revision"] += 1
            self.save(space, [row] + [r for r in current if r["id"] != row["id"]])
        return row
