"""Interactive synthetic demonstration. No production sessions."""

import os
from html import escape
from typing import Annotated, Literal
from uuid import UUID

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.assistant import USE_MODEL
from backend.demo_limits import DemoLimits
from backend.desk import PROFILES, Conflict, Desk
from backend.search import CASES, GUIDE, ROOT, allowed, read

TICKETS = {case["id"]: case for case in read(CASES)}
ARTICLES = {a["id"]: a for a in read(GUIDE)}
app = FastAPI(title="lms support · учебный стенд", version="0.4.0")
public_demo = os.getenv("PUBLIC_DEMO") == "1"
dsn = os.getenv("SUPPORT_DB")

if public_demo:
    limits = DemoLimits()

    @app.middleware("http")
    async def limit_demo(request, call_next):
        if request.url.path.startswith("/api/"):
            error = limits.check(request.method, request.headers)
            if error:
                message = {
                    411: "Укажите размер запроса",
                    413: "Слишком большой запрос",
                    429: "Стенд занят. Повторите через минуту.",
                }
                return JSONResponse({"detail": message[error]}, status_code=error)
        return await call_next(request)


@app.get("/health")
def health():
    if dsn:
        desk.check()
        return {
            "status": "ok",
            "mode": "postgres",
            "engine": engine,
            "version": os.getenv(
                "RENDER_GIT_COMMIT", os.getenv("APP_REVISION", "development")
            ),
            "environment": "render"
            if public_demo
            else os.getenv("SUPPORT_ENV", "local"),
        }
    return {"status": "ok", "mode": "demo", "cases": len(TICKETS)}


def summary(case):
    return {
        **{k: case[k] for k in ("id", "role", "title", "message")},
        **{k: case["expected"][k] for k in ("category", "priority", "route")},
    }


def lookup(case_id):
    if case_id not in TICKETS:
        raise HTTPException(404, "Пример не найден")
    return TICKETS[case_id]


def reference(case):
    expected = case["expected"]
    article = ARTICLES.get(expected["source"])
    if (
        expected["route"] == "answer"
        and article
        and allowed(article, case["role"], case["grants"])
    ):
        return article
    return None


@app.get("/api/examples")
def examples():
    return [summary(c) for c in TICKETS.values()]


@app.get("/api/examples/{case_id}")
def preview(case_id: str):
    """The trusted demo record supplies role and course-scoped grants."""
    case = lookup(case_id)
    article = reference(case)
    if case["expected"]["route"] == "answer" and not article:
        raise HTTPException(409, "Нужна проверка администратором")
    return {
        **summary(case),
        "mode": "demo",
        "context": case["context"],
        "reason": case["expected"]["check"],
        "article": article["text"] if article else None,
        "citation": {
            "title": article["title"],
            "version": article["version"],
            "href": f"/api/examples/{case_id}/sources/{article['id']}#section",
        }
        if article
        else None,
    }


@app.get("/api/examples/{case_id}/sources/{article_id}", response_class=HTMLResponse)
def source(case_id: str, article_id: str):
    article = reference(lookup(case_id))
    if not article or article["id"] != article_id:
        raise HTTPException(404, "Фрагмент недоступен")
    title = escape(article["title"])
    text = escape(article["text"])
    return f"""<!doctype html><html lang="ru"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{title} · lms support</title><link rel="stylesheet" href="/main.css">
    <main class="source" id="section"><small>Окели знания · Учебная справка · Версия {article["version"]}</small>
    <h1>{title}</h1><p>{text}</p><a href="/#ticket-{case_id}">К обращению № {case_id}</a></main></html>"""


if dsn:
    import psycopg

    from backend.postgres import PostgresDesk

    @app.exception_handler(psycopg.InterfaceError)
    @app.exception_handler(psycopg.OperationalError)
    async def storage_unavailable(request, exc):
        return JSONResponse(
            {
                "detail": "Хранилище временно недоступно. Проверьте историю и повторите через несколько секунд."
            },
            status_code=503,
            headers={"Retry-After": "3", "Cache-Control": "no-store"},
        )

    desk = PostgresDesk(dsn)
    from backend.routers.tickets import routes

    configured = os.getenv("SUPPORT_MODEL")
    engine = (
        configured if configured in ("gateway", "portable", "local35") else "fallback"
    )
    # Synthetic session cookies and debug tooling never ship on the shared web service.
    if not public_demo:
        from backend.routers.ai import router as ai_router

        app.include_router(ai_router)
        app.include_router(routes(desk))
else:
    desk = (
        Desk(max_spaces=128) if public_demo else Desk(os.getenv("DESK_DB", ":memory:"))
    )
    engine = "qwen" if USE_MODEL else "guide"
Space = Annotated[str, Header(alias="X-Demo-Desk", pattern=r"^[a-f0-9]{32}$")]


class Command(BaseModel):
    client_key: UUID | None = None
    viewer: str
    action: Literal["create", "send", "close", "confirm", "reopen", "escalate"]
    key: str = ""
    revision: int = 0
    text: str = Field(default="", max_length=2000)
    suggestion: bool = False


def present(row, viewer):
    data = {k: v for k, v in row.items() if k != "grants"}
    if not dsn and viewer == "admin" and row["id"] in TICKETS:
        data["context"] = TICKETS[row["id"]]["context"]
    data["messages"] = [
        {
            **m,
            "links": [
                {
                    "title": ARTICLES[k]["title"],
                    "version": ARTICLES[k]["version"],
                    "text": ARTICLES[k]["text"],
                }
                for k in m.get("sources", [])
                if allowed(ARTICLES[k], row["role"], row["grants"])
            ],
        }
        for m in row["messages"]
    ]
    return data


@app.get("/api/desk")
def inbox(space: Space, viewer: str):
    try:
        rows = desk.list(space, viewer)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {
        "profiles": {
            key: {"name": value[0], "role": value[1]} for key, value in PROFILES.items()
        },
        "engine": engine,
        "tickets": [present(r, viewer) for r in rows],
    }


@app.post("/api/desk")
def execute(space: Space, command: Command):
    try:
        params = command.model_dump(exclude=set() if dsn else {"client_key"})
        return present(desk.apply(space, **params), command.viewer)
    except Conflict as exc:
        raise HTTPException(
            409, "Заявка изменилась. Проверьте последние сообщения."
        ) from exc
    except KeyError as exc:
        raise HTTPException(404, "Заявка не найдена") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


app.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True), name="web")
