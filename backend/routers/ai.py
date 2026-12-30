"""Local-only recommendation API. No caller-supplied ticket is modified."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.assistant import GUIDE_BY_ID
from ml.models.baseline import infer
from ml.tracing.spans import dashboard

router = APIRouter()
Text = Annotated[str, Field(min_length=1, max_length=2000)]


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(min_length=1, max_length=64)
    version: int = Field(ge=1)
    text: str = Field(min_length=1, max_length=1000)


class Analysis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    revision: int = Field(ge=1, strict=True)
    role: Literal["student", "teacher", "editor"]
    message: Text
    facts: str = Field(max_length=800)
    history: list[Text] = Field(max_length=3)
    clarifications_used: Literal[0, 1]
    evidence: list[Evidence] = Field(max_length=3)

    @model_validator(mode="after")
    def check_docs(self):
        for d in self.evidence:
            article = GUIDE_BY_ID.get(d.id)
            if (
                not article
                or article["version"] != d.version
                or article["text"] != d.text
                or article["requires"]
                or (article["roles"] and self.role not in article["roles"])
            ):
                raise ValueError("Используйте актуальный разрешённый фрагмент справки")
        return self


@router.post("/internal/v1/triage")
async def triage(item: Analysis):
    task = item.model_dump(exclude={"request_id", "revision"})
    try:
        proposal, model = await run_in_threadpool(infer, task, item.request_id)
        keys = {(s.id, s.version) for s in proposal.sources}
        if len(keys) != len(proposal.sources) or not keys <= {
            (d.id, d.version) for d in item.evidence
        }:
            raise ValueError("citation")
        if item.clarifications_used and proposal.suggested_route == "clarify":
            raise ValueError("repeated question")
        return {
            **proposal.model_dump(),
            "draft": proposal.draft.strip() or None,
            "request_id": item.request_id,
            "revision": item.revision,
            "model_version": model,
        }
    except Exception as exc:
        raise HTTPException(
            503, "Анализ недоступен. Передайте заявку администратору."
        ) from exc


@router.get("/traces", response_class=HTMLResponse)
def traces(request_id: UUID | None = None):
    return HTMLResponse(
        dashboard(str(request_id) if request_id else None),
        headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'",
        },
    )
