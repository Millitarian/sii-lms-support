"""Lab 2. Private synthetic services for checking the proposed boundaries."""

import json
import os
from typing import Annotated, Literal
from urllib.request import Request, urlopen
from uuid import UUID

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from backend.search import CASES, read

SERVICE = os.environ["DESIGN_SERVICE"]
app = FastAPI(title=f"lms support / {SERVICE}")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidence(Strict):
    id: str = Field(min_length=1, max_length=64)
    version: int = Field(ge=1)
    text: str = Field(min_length=1, max_length=1000)


class Analysis(Strict):
    request_id: UUID
    revision: int = Field(ge=1)
    role: Literal["student", "teacher", "editor"]
    message: str = Field(min_length=1, max_length=2000)
    facts: str = Field(max_length=800)
    history: list[Annotated[str, Field(max_length=2000)]] = Field(max_length=3)
    evidence: list[Evidence] = Field(max_length=3)
    clarifications_used: Literal[0, 1]


@app.get("/health")
def health():
    return {"service": SERVICE, "status": "ok", "mode": "stub"}


if SERVICE == "facts":

    @app.get("/internal/v1/facts/{case_id}")
    def facts(case_id: str):
        for row in read(CASES):
            if row["id"] == case_id:
                return {
                    "role": row["role"],
                    "facts": row["context"],
                    "grants": row["grants"],
                }
        raise HTTPException(404, "Unknown fixture")

elif SERVICE == "inference":

    @app.post("/predict")
    def predict(item: Analysis):
        # A stub never claims the model has solved a ticket.
        return {
            "suggested_route": "admin",
            "priority": "unknown",
            "category": "other",
            "model_version": "stub-v1",
        }

elif SERVICE == "triage":

    @app.post("/internal/v1/triage")
    def analyze(item: Analysis):
        req = Request(
            "http://inference:8080/predict",
            data=item.model_dump_json().encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urlopen(req, timeout=4) as response:
                result = json.load(response)
            if result != {
                "suggested_route": "admin",
                "priority": "unknown",
                "category": "other",
                "model_version": "stub-v1",
            }:
                raise ValueError("Unexpected stub output")
        except (OSError, ValueError) as exc:
            raise HTTPException(503, "Analysis unavailable") from exc
        return {
            **result,
            "request_id": item.request_id,
            "revision": item.revision,
            "sources": [],
            "draft": None,
            "reason": "manual_review",
        }
else:
    raise RuntimeError("Unknown design service")
