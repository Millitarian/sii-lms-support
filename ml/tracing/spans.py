"""Bounded, local OpenTelemetry sink. No cloud telemetry or raw exceptions."""

import json
import os
import re
import sqlite3
import tempfile
from html import escape
from pathlib import Path

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    SimpleSpanProcessor,
    SpanExporter,
    SpanExportResult,
)

SCHEMA = """CREATE TABLE IF NOT EXISTS calls(
    id INTEGER PRIMARY KEY, request_id TEXT, started TEXT, ms INTEGER,
    attempt INTEGER, model TEXT, outcome TEXT, input_tokens INTEGER,
    output_tokens INTEGER, prompt TEXT, completion TEXT)"""


def connection():
    path = os.getenv("TRACE_DB") or str(
        Path(tempfile.gettempdir()) / "sii-traces.sqlite3"
    )
    db = sqlite3.connect(path, timeout=3)
    db.row_factory = sqlite3.Row
    db.execute(SCHEMA)
    return db


def scrub(value):
    text = json.dumps(value, ensure_ascii=False, indent=2)
    for name in (
        "LOCAL_MODELS_LITELLM_API_KEY",
        "LITELLM_URL",
        "LITELLM_MODEL",
        "PGPASSWORD",
    ):
        v = os.getenv(name)
        if v and len(v) > 5:
            text = text.replace(v, "[скрыто]")
    return re.sub(
        r"(?i)https?://[^\s\"]+|[\w.+-]+@[\w.-]+|(?:\+?\d[ ()-]?){9,}|(?:dsp_|sk-|bearer\s+)[\w.-]+",
        "[скрыто]",
        text,
    )[:12000]


class SQLiteExporter(SpanExporter):
    def export(self, spans):
        try:
            db = connection()
            with db:
                for span in spans:
                    a = span.attributes
                    db.execute(
                        """INSERT INTO calls VALUES(NULL,?,datetime(?,'unixepoch'),?,?,?,?,?,?,?,?)""",
                        (
                            a["request_id"],
                            span.start_time / 1e9,
                            round((span.end_time - span.start_time) / 1e6),
                            a["attempt"],
                            a["model"],
                            a.get("outcome", "error"),
                            a.get("input", 0),
                            a.get("output", 0),
                            f"prompt_version = {a['version']}\n{a['prompt']}",
                            a.get("completion", ""),
                        ),
                    )
                db.execute(
                    "DELETE FROM calls WHERE id <= (SELECT max(id)-500 FROM calls)"
                )
            db.close()
            return SpanExportResult.SUCCESS
        except sqlite3.Error:
            print("Trace storage unavailable", flush=True)
            return SpanExportResult.FAILURE


provider = TracerProvider()
provider.add_span_processor(SimpleSpanProcessor(SQLiteExporter()))
tracer = provider.get_tracer("support.llm", "1.0")


def dashboard(request_id=None):
    db = connection()
    rows = db.execute(
        """SELECT * FROM calls WHERE (? IS NULL OR request_id=?)
         ORDER BY id DESC LIMIT 50""",
        (request_id, request_id),
    ).fetchall()
    db.close()
    html = """<!doctype html><html lang="ru"><meta charset="utf-8"><title>lms support · Анализ обращений</title>
    <style>body{font:16px/1.5 system-ui;color:#123440;background:#f2f7f8;max-width:1120px;margin:40px auto;padding:0 20px}
    details{background:white;border:1px solid #d5e4e6;padding:14px 18px;margin:10px 0;border-radius:12px}
    summary{cursor:pointer;overflow-wrap:anywhere}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f6f7;padding:15px}
    small,a,b{color:#006877}input,button{padding:10px;border:1px solid #9ab4ba;border-radius:6px;max-width:95%}button{background:#006877;color:white}
    </style><h1>Вызовы модели</h1><p>Время UTC · Длительность в мс · Токены входа и выхода · Последние 50 вызовов</p>
    <form><input name="request_id" size="38" placeholder="Идентификатор анализа"> <button>Найти</button> <a href="/traces">Все вызовы</a></form>"""
    for r in rows:
        html += f"""<details><summary><b>{escape(r["model"])} · {escape(r["outcome"])}</b> · {r["ms"]} мс · {r["input_tokens"]} + {r["output_tokens"]} токенов · попытка {r["attempt"]}<br><small>{r["started"]} · {escape(r["request_id"])}</small></summary>
        <h3>Запрос</h3><pre>{escape(r["prompt"])}</pre><h3>Ответ</h3><pre>{escape(r["completion"])}</pre></details>"""
    return html if rows else html + "<p>Записей пока нет.</p>"
