"""Promote a verified main tree without rewriting stand or sharing a deploy URL."""

import json
import os
import subprocess
import time
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


class RejectRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def notify(hook):
    if not hook:
        print("Stand is ready. Waiting for Render (manual or On Commit).")
        return
    url = urlsplit(hook)
    if (
        url.scheme != "https"
        or url.netloc != "api.render.com"
        or not url.path.startswith("/deploy/")
    ):
        raise ValueError("Check Render hook in repository secrets")
    try:
        with build_opener(RejectRedirect()).open(
            Request(hook, data=b""), timeout=30
        ) as resp:
            print("Render accepted request", resp.status)
    except Exception:
        raise RuntimeError(
            "Render hook failed. Inspect the service dashboard."
        ) from None


def promote(sha, event):
    git(
        "fetch",
        "origin",
        "refs/heads/main:refs/remotes/origin/main",
        "refs/heads/stand:refs/remotes/origin/stand",
    )
    if git("rev-parse", "origin/main") != sha:
        raise RuntimeError("A newer main exists")
    previous = git("rev-parse", "origin/stand")
    source = sha if event == "push" else git("rev-parse", previous + "^")
    tree = git("rev-parse", source + "^{tree}")
    revision = previous
    if tree != git("rev-parse", previous + "^{tree}"):
        revision = git("commit-tree", tree, "-p", previous, "-m", "Publish " + source)
        git("push", "origin", revision + ":refs/heads/stand")
    print("Source", source, "previous", previous, "target", revision, flush=True)
    return revision


def ready(url, revision):
    for _ in range(75):
        try:
            with urlopen(url + "/health", timeout=6) as response:
                data = json.load(response)
            if (
                data.get("version") == revision
                and data.get("status") == "ok"
                and data.get("engine") == "portable"
                and data.get("mode") == "postgres"
            ):
                print("Verified", data)
                return
        except (OSError, ValueError):
            pass
        time.sleep(10)
    raise RuntimeError("Render did not report the expected healthy version")


if __name__ == "__main__":
    event = os.environ["GITHUB_EVENT_NAME"]
    if os.environ["GITHUB_REF"] != "refs/heads/main" or event not in {
        "push",
        "workflow_dispatch",
    }:
        raise SystemExit("Delivery is restricted to main")
    target = promote(os.environ["GITHUB_SHA"], event)
    notify(os.getenv("RENDER_DEPLOY_HOOK"))
    ready(os.environ["MVP_URL"], target)
