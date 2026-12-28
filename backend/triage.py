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

PROMPT = (ROOT / "prompts/lab3.txt").read_text("utf8").strip()
VERSION = hashlib.sha256(PROMPT.encode()).hexdigest()[:12]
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
    used = any(m.get("clarification") for m in ticket["messages"])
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


def analyze(ticket, text, suggestion, request_id):
    started = time.monotonic()
    item, policy = payload(ticket, text, suggestion)
    if os.getenv("SUPPORT_MODEL") != "gateway":
        return unavailable(policy[0])
    try:
        proposal, usage = gateway(item, request_id)
        route, category, sources, reason = decide(item, policy, proposal)
        result = {
            "model_version": "gateway",
            "suggested_route": proposal.suggested_route,
            "route": route,
            "category": category,
            "priority": proposal.priority,
            "reason": reason,
            "text": reply_text(item, route, category, sources, proposal.draft),
            "sources": sources,
            "input_tokens": int(usage.get("prompt_tokens") or 0),
            "output_tokens": int(usage.get("completion_tokens") or 0),
        }
    except Exception as exc:
        # Never log the exception body, request text, secret headers or gateway host.
        print("triage unavailable", request_id, type(exc).__name__)
        result = unavailable(policy[0])
    result["elapsed_ms"] = round((time.monotonic() - started) * 1000)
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
