"""Lab 2 ticket contract. Synthetic sessions use the same sandbox as the UI."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Cookie, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.assistant import GUIDE_BY_ID
from backend.desk import PROFILES, Conflict
from backend.search import allowed

Text = Annotated[str, Field(min_length=1, max_length=2000)]
Session = Annotated[str, Cookie(pattern=r"^[a-f0-9]{32}\.[a-z]+$")]


class Create(BaseModel):
    model_config = ConfigDict(extra="forbid")
    client_key: UUID
    message: Text
    suggestion: bool = False
    object_ref: str | None = Field(default=None, max_length=80)


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1, strict=True)
    action: Literal["send", "take", "confirm", "escalate", "close", "reopen"]
    message: Text | None = None

    @model_validator(mode="after")
    def valid(self):
        if (self.action == "send") != (self.message is not None):
            raise ValueError("Текст нужен только для сообщения")
        return self


def identify(session):
    space, viewer = session.split(".")
    if viewer != "admin" and viewer not in PROFILES:
        raise HTTPException(403, "Неверный профиль")
    return space, viewer


def serialize(row):
    messages = []
    for msg in row["messages"]:
        if msg["author"] == "event":
            continue
        refs = [
            {"id": k, "version": GUIDE_BY_ID[k]["version"]}
            for k in msg.get("sources", [])
            if allowed(GUIDE_BY_ID[k], row["role"], row["grants"])
        ]
        messages.append({"author": msg["author"], "body": msg["text"], "sources": refs})
    return {
        "id": int(row["id"]),
        "revision": row["revision"],
        "messages": messages,
        "category": row["category"],
        "priority": row["priority"],
        "status": row["status"],
        "assigned": row["route"] == "admin" and row["status"] == "open",
    }


def routes(desk):
    router = APIRouter(prefix="/api/v1/tickets")

    def change(session, **params):
        space, viewer = identify(session)
        try:
            return serialize(desk.apply(space, viewer, **params))
        except Conflict as exc:
            raise HTTPException(
                409, "Неверная версия или повтор с другим текстом"
            ) from exc
        except KeyError as exc:
            raise HTTPException(404, "Нет видимой заявки") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @router.get("")
    def inbox(
        session: Session,
        status: Literal["open", "closed"] = "open",
        category: str | None = None,
    ):
        return [
            serialize(t)
            for t in desk.list(*identify(session))
            if t["status"] == status and (category is None or t["category"] == category)
        ]

    @router.post("")
    def create(session: Session, payload: Create):
        if identify(session)[1] == "admin":
            raise HTTPException(403, "Нужен профиль заявителя")
        if payload.object_ref:
            raise HTTPException(
                422, "Прототип использует только объект учебного профиля"
            )
        return change(
            session,
            action="create",
            text=payload.message,
            client_key=payload.client_key,
            suggestion=payload.suggestion,
        )

    @router.get("/{id}")
    def detail(session: Session, id: int):
        for row in desk.list(*identify(session)):
            if str(id) == row["id"]:
                return serialize(row)
        raise HTTPException(404, "Нет видимой заявки")

    @router.post("/{id}")
    def event(session: Session, id: int, payload: Change):
        if payload.action == "take" and identify(session)[1] != "admin":
            raise HTTPException(403, "Только администратор")
        return change(
            session,
            action=payload.action,
            revision=payload.revision,
            key=str(id),
            text=payload.message or "",
        )

    return router
