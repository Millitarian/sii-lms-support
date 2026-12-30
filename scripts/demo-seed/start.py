"""One new, isolated training workspace per run. Never clear a shared database."""

import argparse
import json
import os
import uuid
from pathlib import Path
from urllib.request import Request, urlopen

PUBLIC = "https://sii-lms-support.onrender.com"
LOCAL = "http://127.0.0.1:8090"
BASE = Path(__file__).resolve().parents[2] / "docs/quality/golden-dataset"
CASES = {
    x["id"]: x["input"]["message"]
    for name in ("v3", "rephrased", "search-audit")
    for x in json.loads((BASE / (name + ".json")).read_text("utf8"))
}


def health(root):
    with urlopen(root + "/health", timeout=100) as response:
        info = json.load(response)
    if (
        info["status"] != "ok"
        or info["engine"] != "portable"
        or info["mode"] != "postgres"
    ):
        raise RuntimeError("The support desk is not ready")
    return info


def request(root, space, command=None):
    req = Request(
        root + "/api/desk" + ("?viewer=admin" if command is None else ""),
        data=json.dumps(command).encode() if command is not None else None,
        headers={"X-Demo-Desk": space, "Content-Type": "application/json"},
    )
    with urlopen(req, timeout=45) as response:
        return json.load(response)


def seed(root):
    space = uuid.uuid4().hex
    if request(root, space)["tickets"]:
        raise RuntimeError("Workspace not empty")
    for who, key, topic in [
        ("anna", "12", "competency"),
        ("maria", "09", "feedback"),
        ("ivan", "04", "account"),
    ]:
        row = request(
            root,
            space,
            {
                "viewer": who,
                "text": CASES[key],
                "action": "create",
                "client_key": str(uuid.uuid4()),
                "suggestion": key == "09",
            },
        )
        if row["category"] != topic or row["route"] != (
            "answer" if key == "12" else "admin"
        ):
            raise RuntimeError("Unexpected action for " + key)
        if key == "12":
            request(
                root,
                space,
                {
                    "viewer": who,
                    "action": "confirm",
                    "key": row["id"],
                    "revision": row["revision"],
                },
            )
    tickets = request(root, space)["tickets"]
    if sorted((r["category"], r["status"]) for r in tickets) != [
        ("account", "open"),
        ("competency", "closed"),
        ("feedback", "open"),
    ]:
        raise RuntimeError("Unexpected inbox")
    return space


def browser_context(browser, root, space, **options):
    return browser.new_context(
        storage_state={
            "cookies": [],
            "origins": [
                {
                    "origin": root,
                    "localStorage": [{"name": "lms-support.desk", "value": space}],
                }
            ],
        },
        **options,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--local", action="store_true", help="Use isolated staging on 8090")
    ap.add_argument(
        "--check", action="store_true", help="Verify data without a browser"
    )
    ap.add_argument("--revision", help="Require this full Git SHA")
    args = ap.parse_args()
    root = LOCAL if args.local else PUBLIC
    info = health(root)
    if args.revision and info["version"] != args.revision:
        raise SystemExit("Unexpected revision. Check /health")
    print(root, info["version"], flush=True)
    space = seed(root)
    print("Ready: 2 open, 1 closed, 1 suggestion (included in open).", flush=True)
    if not args.check:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=False, executable_path=os.getenv("DEMO_CHROMIUM") or None
            )
            ctx = browser_context(browser, root, space, no_viewport=True)
            ctx.new_page().goto(root + "/#inbox")
            chat = ctx.new_page()
            chat.goto(root + "/#chat-ivan")
            chat.bring_to_front()
            try:
                input("Press Enter after the demonstration to close these windows. ")
            finally:
                browser.close()
