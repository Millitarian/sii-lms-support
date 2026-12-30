"""Opt-in development database for only the new local RAG demo."""

import os
import secrets
import subprocess
from pathlib import Path


def isolated_db():
    port = 55435
    os.environ["MVP_DB_PORT"] = str(port)
    base = [
        "docker",
        "compose",
        "-p",
        "sii-lab4-rag",
        "-f",
        "compose.yml",
        "-f",
        "compose.host.yml",
    ]
    subprocess.run(base + ["up", "--wait", "-d", "db"], check=True)
    password = secrets.token_hex(24)
    sql = [
        "BEGIN;",
        "SELECT pg_advisory_xact_lock(301);",
        "CREATE TABLE IF NOT EXISTS migrations(version integer PRIMARY KEY);",
    ]
    for number, filename in [(2, "002_mvp.sql"), (3, "003_limits.sql")]:
        sql.extend(
            [
                f"SELECT NOT EXISTS(SELECT 1 FROM migrations WHERE version={number}) AS apply \\gset",
                r"\if :apply",
                (Path("database") / filename).read_text("utf8"),
                f"INSERT INTO migrations VALUES({number});",
                r"\endif",
            ]
        )
    sql.extend(
        [
            "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='rag_app') THEN CREATE ROLE rag_app LOGIN; END IF; END $$;",
            f"ALTER ROLE rag_app PASSWORD '{password}';",
            "GRANT USAGE,CREATE ON SCHEMA public TO rag_app;",
            "GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO rag_app;",
            "GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO rag_app;",
            "COMMIT;",
        ]
    )
    result = subprocess.run(
        base
        + [
            "exec",
            "-T",
            "db",
            "psql",
            "-X",
            "-q",
            "-U",
            "support",
            "-d",
            "support",
            "-v",
            "ON_ERROR_STOP=1",
        ],
        input="\n".join(sql).encode("utf8"),
        capture_output=True,
    )
    if result.returncode:
        raise RuntimeError("Demo database setup failed")
    return f"host=127.0.0.1 port={port} dbname=support user=rag_app password={password} connect_timeout=3"
