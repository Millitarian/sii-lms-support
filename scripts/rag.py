"""Isolated Lab 4 runs and the existing chat UI. Only 'gateway' may call an external API."""

import argparse
import os
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path

from local_runtime import ROOT, attach

MODES = {
    "control": ("portable", "release"),
    "search": ("portable", "e5"),
    "local": ("local35", "e5"),
    "gateway": ("gateway", "e5"),
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--serve", type=int)
    parser.add_argument(
        "--demo-db",
        action="store_true",
        help="Use only with --serve, creates an isolated local Postgres on 55435",
    )
    args = parser.parse_args()
    if args.demo_db and not args.serve:
        parser.error("--demo-db requires --serve")
    if bool(args.out) == bool(args.serve):
        parser.error("Select --out DIRECTORY or --serve PORT")
    provider, search = MODES[args.mode]
    if provider == "gateway":
        if not all(
            os.getenv(k)
            for k in ("LITELLM_URL", "LITELLM_MODEL", "LOCAL_MODELS_LITELLM_API_KEY")
        ):
            parser.error("Configure a private gateway environment first")
    else:
        for k in ("LITELLM_URL", "LITELLM_MODEL", "LOCAL_MODELS_LITELLM_API_KEY"):
            os.environ.pop(k, None)
    if args.serve and not args.demo_db and not os.getenv("SUPPORT_DB"):
        parser.error("Set SUPPORT_DB for a private demo database")
    if args.out:
        args.out = args.out.resolve()
        args.out.mkdir(exist_ok=True, parents=True)
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    if args.demo_db:
        from rag_desk import isolated_db

        os.environ["SUPPORT_DB"] = isolated_db()
    os.environ.update(
        SUPPORT_MODEL=provider,
        SUPPORT_VARIANT="release",
        SUPPORT_RETRIEVAL=search,
        SUPPORT_TOOL="auto",
        SUPPORT_FULL_OPTIONS="0",
        SUPPORT_CACHE="1" if args.serve else "0",
    )
    with ExitStack() as stack:
        if search == "e5":
            attach(stack, "e5")
        if provider == "local35":
            attach(stack, "qwen")
        if args.serve:
            import uvicorn

            uvicorn.run(
                "backend.app:app", host="127.0.0.1", port=args.serve, access_log=False
            )
        else:
            for data in ("rephrased", "v3"):
                dest = args.out / (args.mode + "-" + data + ".json")
                subprocess.run(
                    [
                        sys.executable,
                        "-X",
                        "utf8",
                        "tests/evals/collect.py",
                        "--data",
                        f"docs/quality/golden-dataset/{data}.json",
                        "--out",
                        str(dest),
                    ],
                    check=True,
                )


if __name__ == "__main__":
    main()
