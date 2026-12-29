"""One-command local staging rollout or rollback. The database is never replaced."""

import argparse
import json
import os
import subprocess
from urllib.request import urlopen


def switch(tag):
    name = "sii-lab4:" + tag
    image = subprocess.check_output(
        ["docker", "image", "inspect", name, "-f", "{{.Id}}"], text=True
    ).strip()
    cmd = [
        "docker",
        "compose",
        "-f",
        "compose.yml",
        "-f",
        "compose.staging.yml",
        "-f",
        "compose.release.yml",
    ]
    env = {**os.environ, "RELEASE_IMAGE": name, "APP_REVISION": image}
    subprocess.run(
        [
            *cmd,
            "up",
            "--no-deps",
            "--force-recreate",
            "--no-build",
            "--wait",
            "-d",
            "app",
        ],
        env=env,
        check=True,
    )
    cid = subprocess.check_output([*cmd, "ps", "-q", "app"], env=env, text=True).strip()
    actual = subprocess.check_output(
        ["docker", "inspect", "-f", "{{.Image}}", cid], text=True
    ).strip()
    with urlopen(
        "http://127.0.0.1:" + os.getenv("STAGE_PORT", "8085") + "/health", timeout=10
    ) as r:
        health = json.load(r)
    if image != actual or health["status"] != "ok" or health["mode"] != "postgres":
        raise RuntimeError("Rollout not healthy")
    print(json.dumps({"tag": tag, "digest": actual, "health": health}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["rollback", "restore"])
    switch(
        "before-rollout" if parser.parse_args().operation == "rollback" else "candidate"
    )
