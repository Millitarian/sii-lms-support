"""Synthetic UC checks. Concurrency is hard-wired to an isolated local release."""

import argparse
import json
import math
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from urllib.error import HTTPError
from urllib.request import Request, urlopen

LOCAL = "http://127.0.0.1:8090"
RENDER = "https://sii-lms-support.onrender.com"
MISSING = "http://127.0.0.1:8091"
TASKS = [
    ("anna", "Почему следующий курс не открывается?", "answer"),
    ("max", "Не получается загрузить", "clarify"),
    ("ivan", "У всей группы белый экран на аттестации", "admin"),
    ("maria", "Позовите администратора", "admin"),
]


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def fetch(root, space, path, body=None, expected=200):
    req = Request(
        root + path,
        data=json.dumps(body).encode() if body else None,
        headers={"X-Demo-Desk": space, "Content-Type": "application/json"},
    )
    try:
        res = urlopen(req, timeout=60)
    except HTTPError as exc:
        res = exc
    with res:
        assert res.status == expected, (path, res.status, expected)
        if expected == 503:
            assert res.headers["Retry-After"] == "3"
            assert json.load(res)["detail"].startswith("Хранилище временно")
            return res.status
        return json.load(res)


def create(i):
    viewer, text, _ = TASKS[i % 4]
    return {
        "viewer": viewer,
        "action": "create",
        "text": text,
        "client_key": str(uuid.uuid4()),
    }


def walkthrough(root, report):
    for i, (viewer, _, route) in enumerate(TASKS):
        space = uuid.uuid4().hex
        steps = []

        def post(data, space=space, steps=steps):
            start = time.monotonic()
            r = fetch(root, space, "/api/desk", data)
            steps.append(
                {
                    "action": data["action"],
                    "route": r["route"],
                    "status": r["status"],
                    "ms": round(1000 * (time.monotonic() - start)),
                    "http": 200,
                }
            )
            return r

        row = post(create(i))
        number = row["id"]
        assert row["route"] == route and row["status"] == "open"
        assert row["messages"][-1]["engine"].startswith("SmolLM2")

        def update(action, who=viewer, text="", number=number):
            nonlocal row
            row = post(
                {
                    "key": number,
                    "viewer": who,
                    "revision": row["revision"],
                    "action": action,
                    "text": text,
                }
            )
            assert row["id"] == number

        if i == 0:
            assert (
                row["messages"][-1]["links"]
                and "17 из 18" in row["messages"][-1]["text"]
            )
            update("confirm")
            assert row["status"] == "closed"
        elif i == 1:
            update("send", viewer, "Не знаю")
            assert row["route"] == "admin"
        elif i == 2:
            assert row["priority"] == "high"
        else:
            update("send", "admin", "Проверяю")
            update("close", "admin")
            assert row["status"] == "closed"
            update("reopen")
            assert row["status"] == "open" and row["route"] == "admin"
            assert "Проверяю" in [m["text"] for m in row["messages"]]
        saved = fetch(root, space, "/api/desk?viewer=admin")["tickets"]
        assert (
            len(saved) == 1
            and saved[0]["id"] == number
            and saved[0]["status"] == row["status"]
        )
        report[f"UC-0{i + 1}"] = steps


def request_one(i):
    space = uuid.uuid4().hex
    start = time.monotonic()
    try:
        row = fetch(LOCAL, space, "/api/desk", create(i))
        elapsed = round(1000 * (time.monotonic() - start))
        reply = row["messages"][-1]
        ok = (
            row["route"] == TASKS[i % 4][2]
            and reply["engine"].startswith("SmolLM2")
            and (i % 4 != 2 or row["priority"] == "high")
        )
        return {
            "uc": i % 4 + 1,
            "ms": elapsed,
            "ok": ok,
            "engine": reply["engine"],
            "route": row["route"],
        }
    except Exception as exc:
        return {
            "uc": i % 4 + 1,
            "ms": round(1000 * (time.monotonic() - start)),
            "ok": False,
            "error": type(exc).__name__,
        }


def load_test(report):
    assert report["health"]["environment"] == "staging"
    assert request_one(0)["ok"]
    report["levels"] = []
    for workers in (1, 4, 8, 16, 24, 32, 40):
        n = max(20, workers * 2)
        with ThreadPoolExecutor(workers) as pool:
            start = time.monotonic()
            rows = list(pool.map(request_one, range(n)))
            t = time.monotonic() - start
        times = sorted(row["ms"] for row in rows)
        p95 = times[math.ceil(0.95 * n) - 1]
        failed = sum(not r["ok"] for r in rows)
        level = {
            "workers": workers,
            "n": n,
            "seconds": round(t, 3),
            "rps": round(n / t, 2),
            "median": median(times),
            "p95": p95,
            "worst": max(times),
            "failures": failed,
        }
        print(level, flush=True)
        report["levels"].append({**level, "rows": rows})
        if failed or p95 > 8000:
            break


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode", choices=["local", "render", "load", "missing", "db-down"]
    )
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = {"missing": MISSING, "render": RENDER}.get(args.mode, LOCAL)
    report = {"mode": args.mode, "started": now()}
    space = uuid.uuid4().hex
    if args.mode == "db-down":
        for path, body in [
            ("/health", None),
            ("/api/desk?viewer=anna", None),
            ("/api/desk", create(0)),
        ]:
            report[path] = fetch(root, space, path, body, 503)
    else:
        report["health"] = fetch(root, space, "/health")
        if args.mode == "load":
            load_test(report)
        elif args.mode == "missing":
            row = fetch(root, space, "/api/desk", create(0))
            report.update(
                route=row["route"],
                status=row["status"],
                priority=row["priority"],
                engine=row["messages"][-1]["engine"],
                http=200,
            )
            assert (
                report["engine"] == "fallback"
                and row["route"] == "admin"
                and row["status"] == "open"
            )
            assert (
                fetch(root, space, "/api/desk?viewer=admin")["tickets"][0]["id"]
                == row["id"]
            )
        else:
            walkthrough(root, report)
    report.update(ended=now(), result="pass")
    args.output.write_text(json.dumps(report, indent=2) + "\n", "utf8", newline="\n")
    print(args.mode, "PASS", report["started"], report["ended"])


if __name__ == "__main__":
    main()
