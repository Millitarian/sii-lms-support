"""Read-only demo. IDs refer only to synthetic cases."""

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads(
    (ROOT / "docs/quality/golden-dataset/lab1.json").read_text(encoding="utf-8")
)
ARTICLES = json.loads((ROOT / "data/articles.json").read_text(encoding="utf-8"))
app = FastAPI(title="Первая линия · учебный стенд", version="0.1.0")


@app.get("/health")
def health():
    return {"status": "ok", "mode": "demo", "cases": len(CASES)}


@app.get("/api/examples")
def examples():
    return [{key: case[key] for key in ("id", "message", "context")} for case in CASES]


@app.get("/api/examples/{case_id}")
def preview(case_id: str):
    """Show the designed response. No model or state changes on this endpoint."""
    case = next((item for item in CASES if item["id"] == case_id), None)
    if not case:
        raise HTTPException(404, "Пример не найден")
    expected = case["expected"]
    return {
        "mode": "demo",
        "route": expected["route"],
        "priority": expected["priority"],
        "reason": expected["check"],
        "article": ARTICLES[case["article"]] if expected["route"] == "answer" else None,
    }


app.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True), name="web")
