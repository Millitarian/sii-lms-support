"""One free demo container. The primary Compose stack uses its own DB volume."""

import os
import subprocess
import tempfile
from pathlib import Path

import uvicorn


def serve():
    uvicorn.run(
        "backend.app:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8080")),
        access_log=False,
    )


def main():
    if os.getenv("PUBLIC_DEMO") != "1" or os.getenv("SUPPORT_DB"):
        serve()
        return
    root = Path(tempfile.mkdtemp(prefix="tickets-"))
    db = root / "pg"
    pg = Path("/usr/lib/postgresql/17/bin")
    subprocess.run(
        [
            pg / "initdb",
            "-D",
            db,
            "-U",
            "support",
            "--auth-local=trust",
            "--auth-host=reject",
            "--no-locale",
            "-E",
            "UTF8",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    flags = f"-k {root} -c listen_addresses='' -c shared_buffers=12MB -c max_connections=18 -c work_mem=1MB"
    ctl = [pg / "pg_ctl", "-D", db]
    subprocess.run([*ctl, "-w", "-o", flags, "start"], check=True)
    try:
        subprocess.run(
            [
                pg / "psql",
                "-X",
                "-v",
                "ON_ERROR_STOP=1",
                "-h",
                root,
                "-d",
                "postgres",
                "-U",
                "support",
                "-f",
                "database/schema.sql",
            ],
            check=True,
        )
        os.environ.update(
            SUPPORT_DB=f"host={root} user=support dbname=postgres connect_timeout=3",
            SUPPORT_MODEL="portable",
            TRACE_DB=str(root / "traces.sqlite3"),
        )
        serve()
    finally:
        subprocess.run([*ctl, "-m", "fast", "stop"], check=False)


if __name__ == "__main__":
    main()
