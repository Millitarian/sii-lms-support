"""One model proposal per synthetic ticket. Only application code can apply it."""

import hashlib
import json
import os
import re
import time
from http.client import HTTPSConnection
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field

from backend.assistant import ACK, GUIDE_BY_ID, TRANSFER, options
from backend.search import ROOT, retrieve
from ml.models.rank import refine
from ml.tracing.spans import scrub, tracer


class Transient(Exception):
    pass


PROMPT = (ROOT / "prompts/lab3.txt").read_text("utf8").strip()
# In portable mode the instruction and option builder live in portable.py.
_template = (
    Path(__file__).with_name("portable.py").read_text("utf8")
    if os.getenv("SUPPORT_MODEL") == "portable"
    else PROMPT
)
VERSION = hashlib.sha256(_template.encode()).hexdigest()[:12]
FACTS = {
    "previous_locked": "В траектории задан порядок прохождения. В предыдущем курсе выполнено 17 из 18 обязательных шагов.",
    "practice_received": "Работа получена, оценка ещё не опубликована.",
    "assigned_group": "Преподаватель назначен на эту группу.",
    "edit_course": "Есть право редактирования этого курса.",
}


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str
    version: int = Field(ge=1)


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    category: Literal[
        "access",
        "account",
        "incident",
        "feedback",
        "about",
        "learning",
        "competency",
        "editing",
        "practice",
        "other",
    ]
    priority: Literal["normal", "high"]
    suggested_route: Literal["answer", "clarify", "admin"]
    reason: str = Field(min_length=1, max_length=300)
    draft: str = Field(max_length=2000)
    sources: list[Source] = Field(max_length=3)


def gateway(item, request_id):
    """No redirects. Only send the filtered input to the configured HTTPS host."""
    secrets = Path("/run/secrets")
    if os.getenv("LITELLM_URL"):
        url, model, key = [
            os.environ[name].strip()
            for name in ("LITELLM_URL", "LITELLM_MODEL", "LOCAL_MODELS_LITELLM_API_KEY")
        ]
    else:
        url, model, key = [
            (secrets / name).read_text("utf8").strip()
            for name in ("url", "model", "key")
        ]
    dest = urlsplit(url)
    if (
        dest.scheme != "https"
        or not dest.hostname
        or dest.username
        or dest.password
        or dest.query
        or dest.fragment
        or not dest.path.rstrip("/").endswith("/v1")
        or not model
        or not key
    ):
        raise ValueError("Invalid gateway configuration")
    body = {
        "model": model,
        "temperature": 0,
        "max_tokens": 320,
        "chat_template_kwargs": {"enable_thinking": False},
        "messages": [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": json.dumps(item, ensure_ascii=False)},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "support_triage",
                "strict": True,
                "schema": Proposal.model_json_schema(),
            },
        },
    }
    conn = HTTPSConnection(dest.hostname, dest.port or 443, timeout=6)
    try:
        conn.request(
            "POST",
            dest.path.rstrip("/") + "/chat/completions",
            json.dumps(body).encode(),
            {
                "Authorization": "Bearer " + key,
                "Content-Type": "application/json",
                "X-Request-ID": str(request_id),
            },
        )
        response = conn.getresponse()
        if response.status in (429, 500, 502, 503, 504):
            raise Transient()
        if response.status in (401, 403):
            raise PermissionError()
        if response.status != 200:
            raise ValueError(f"Gateway HTTP {response.status}")
        obj = json.loads(response.read(256000))
        content = obj["choices"][0]["message"]["content"]
        if key in content or dest.hostname in content:
            raise ValueError("Unexpected echo")
        return Proposal.model_validate_json(content), obj.get("usage") or {}
    finally:
        conn.close()


def payload(ticket, text, suggestion):
    prior = ticket["messages"][-3:]
    used = ticket.get("clarified", False) or any(
        m.get("clarification") for m in ticket["messages"]
    )
    query = text
    if used and ticket["route"] == "clarify":
        query = (
            next((m["text"] for m in reversed(prior) if m["author"] == "user"), "")
            + " "
            + text
        )
    previous = prior[-1].get("sources", []) if prior else []
    role, grants = ticket["role"], ticket["grants"]
    topic, rule, required, _ = options(query, role, grants, previous, suggestion)
    if os.getenv("SUPPORT_VARIANT") != "original":
        topic, rule, required = refine(query, role, grants, topic, rule, required)
    if ticket.get("reopened") or ticket.get("kb_state", "current") != "current":
        rule, required = "admin", []
    expanded = query + " " + " ".join(GUIDE_BY_ID[k]["title"] for k in required)
    # A profile can have many independent facts. A vague upload complaint must
    # not inherit the status of an unrelated submission or the next course.
    docs = [
        d
        for d in retrieve(GUIDE_BY_ID.values(), expanded, role, grants)
        if d["id"] in required
    ]
    relevant = {d["requires"] for d in docs}
    facts = " ".join(FACTS[k] for k in grants if k in FACTS and k in relevant)
    facts = ticket.get("facts", facts)
    if ticket.get("reopened"):
        facts += " Обращение открыто заново."
    if suggestion:
        facts += " Заявитель выбрал тип «Предложение»."
    item = {
        "role": role,
        "message": text,
        "facts": facts,
        "history": [m["text"] for m in prior],
        "evidence": [{k: d[k] for k in ("id", "version", "text")} for d in docs],
        "clarifications_used": int(used),
    }
    return item, (topic, rule, required)


def decide(item, policy, proposal):
    """Check links, semantic scope and state independently of the suggested action."""
    topic, rule, required = policy
    p = proposal
    allowed = {(d["id"], d["version"]) for d in item["evidence"]}
    cited = {(s.id, s.version) for s in p.sources}
    route, draft = p.suggested_route, p.draft.strip()
    if rule == "admin":
        return "admin", topic, [], "Требуется администратор по правилам сервиса"
    if p.category in {"account", "incident", "feedback"} or p.priority == "high":
        return "admin", p.category, [], p.reason
    if route == "admin":
        return "admin", p.category, [], p.reason
    if not draft or re.search(r"https?://|парол|код подтверждени", draft, re.I):
        return "admin", p.category, [], "Нет безопасного текста ответа"
    if (
        route == "answer"
        and rule == "answer"
        and required
        and (
            cited <= allowed
            and len(cited) == len(p.sources)
            and set(required) <= {s.id for s in p.sources}
        )
    ):
        return "answer", topic, [s.id for s in p.sources], p.reason
    if (
        route == "clarify"
        and rule == "clarify"
        and not item["clarifications_used"]
        and not cited
        and draft.count("?") == 1
    ):
        return "clarify", p.category, [], p.reason
    return "admin", p.category, [], "Требуется проверка оснований ответа"


def reply_text(item, route, category, sources, draft):
    if route == "admin":
        return ACK.get(category, TRANSFER)
    if route == "answer" and "order" in sources:
        # Completion is known, future access isn't. Use only the adapter's
        # trusted progress and the actual instruction from the cited version.
        article = next(d for d in item["evidence"] if d["id"] == "order")
        return item["facts"] + " " + article["text"]
    return draft.strip()


def infer(item, request_id, attempts=None):
    """Trace every physical attempt, including malformed output and timeout."""
    from ml.models import portable

    mode = os.getenv("SUPPORT_MODEL", "fallback")
    if mode not in ("gateway", "portable"):
        raise ValueError("No inference service")
    attempts = [] if attempts is None else attempts
    model = portable.MODEL if mode == "portable" else "gateway"
    prompt = {"system": PROMPT, "user": item}
    if mode == "portable":
        prompt, options, topic, route, priority = portable.prepare(item)
    for attempt in (1, 2):
        metrics = {"attempt": attempt, "input": 0, "output": 0, "outcome": "error"}
        attempts.append(metrics)
        start = time.monotonic()
        with tracer.start_as_current_span(
            "support.triage", record_exception=False, set_status_on_exception=False
        ) as span:
            span.set_attributes(
                {
                    "request_id": str(request_id),
                    "attempt": attempt,
                    "model": model,
                    "prompt": scrub(prompt),
                    "version": VERSION,
                }
            )
            try:
                if mode == "portable":
                    index, usage = portable.generate(prompt)
                    proposal = Proposal(
                        category=topic,
                        priority=priority,
                        suggested_route=route,
                        reason="Выбрана формулировка " + str(index),
                        draft=options[index],
                        sources=[
                            Source(id=d["id"], version=d["version"])
                            for d in item["evidence"]
                        ],
                    )
                else:
                    proposal, usage = gateway(item, request_id)
                metrics.update(
                    input=int(usage.get("prompt_tokens") or 0),
                    output=int(usage.get("completion_tokens") or 0),
                )
                span.set_attribute("completion", scrub(proposal.model_dump()))
                if proposal.suggested_route == "answer":
                    if not proposal.sources or not proposal.draft.strip():
                        raise ValueError("Ungrounded")
                elif proposal.sources:
                    raise ValueError("Invalid sources")
                metrics["outcome"] = "ok"
                return proposal, model
            except Exception as exc:
                metrics["outcome"] = type(exc).__name__
                if (
                    attempt == 2
                    or isinstance(exc, (ValueError, FileNotFoundError, PermissionError))
                    or not isinstance(exc, (OSError, ConnectionError, Transient))
                ):
                    raise
                time.sleep(0.12)
            finally:
                metrics["ms"] = round((time.monotonic() - start) * 1000)
                span.set_attributes(metrics)
    raise RuntimeError("exhausted")


def analyze(ticket, text, suggestion, request_id):
    started = time.monotonic()
    item, policy = payload(ticket, text, suggestion)
    if os.getenv("SUPPORT_MODEL") not in ("gateway", "portable"):
        return unavailable(policy[0])
    attempts = []
    raw = None
    try:
        proposal, model = infer(item, request_id, attempts)
        raw = proposal.model_dump()
        route, category, sources, reason = decide(item, policy, proposal)
        body = reply_text(item, route, category, sources, proposal.draft)
        if model == "gateway" and route == "admin":
            body = ACK.get(category, TRANSFER)
        result = {
            "model_version": model,
            "suggested_route": proposal.suggested_route,
            "route": route,
            "category": category,
            "priority": proposal.priority,
            "reason": reason,
            "text": body,
            "sources": sources,
        }
    except Exception as exc:
        print("triage unavailable", request_id, type(exc).__name__)
        result = unavailable(policy[0])
    result.update(
        attempts=attempts,
        proposal=raw,
        input_tokens=sum(m["input"] for m in attempts),
        output_tokens=sum(m["output"] for m in attempts),
        elapsed_ms=round((time.monotonic() - started) * 1000),
    )
    return result


def unavailable(topic):
    return {
        "model_version": "fallback",
        "suggested_route": "unavailable",
        "route": "admin",
        "category": topic,
        "priority": "unknown",
        "reason": "Нет валидной рекомендации",
        "text": ACK.get(topic, TRANSFER),
        "sources": [],
        "input_tokens": None,
        "output_tokens": None,
        "elapsed_ms": 0,
    }
