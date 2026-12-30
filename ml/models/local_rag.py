"""Optional loopback inference. Never forward a gateway credential to a local process."""

import json
import math
import os
import re
import time
from functools import lru_cache
from http.client import HTTPConnection

from backend.assistant import GUIDE_BY_ID, TOPICS
from backend.search import ROOT, allowed

MODEL = "Qwen3.5-2B-Q4_K_M"
PROMPT = ROOT / "ml/prompts_v2/local35.txt"
MIN_SCORE = 0.83
MIN_MARGIN = 0.025


def post(service, path, body, timeout):
    token = os.environ.get(f"{service}_LOCAL_KEY")
    port = int(os.environ.get(f"{service}_LOCAL_PORT", "0"))
    if not token or not 1 <= port <= 65535:
        raise OSError("Local model not configured")
    conn = HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request(
            "POST",
            path,
            json.dumps(body, ensure_ascii=False).encode(),
            {"Content-Type": "application/json", "Authorization": "Bearer " + token},
        )
        r = conn.getresponse()
        if r.status != 200:
            raise OSError("Local inference rejected")
        return json.loads(r.read(256000))
    finally:
        conn.close()


def vector(text):
    r = post(
        "E5",
        "/v1/embeddings",
        {"input": text, "model": "e5", "encoding_format": "float"},
        1.5,
    )
    vec = r["data"][0]["embedding"]
    norm = math.hypot(*vec)
    if len(vec) != 384 or not math.isfinite(norm) or norm <= 0:
        raise ValueError("Invalid embedding")
    return tuple(x / norm for x in vec)


@lru_cache(maxsize=64)
def passage(title, text, aliases):
    return vector("passage: " + title + ". " + text + " " + aliases)


def ranked(query, role, grants):
    q = vector("query: " + query)
    hits = []
    for doc in GUIDE_BY_ID.values():
        if allowed(doc, role, grants):
            d = passage(doc["title"], doc["text"], " ".join(doc["aliases"]))
            hits.append((sum(x * y for x, y in zip(q, d, strict=True)), doc["id"]))
    return sorted(hits, reverse=True)


def supplement(query, role, grants, policy, stats):
    # Only first, ambiguous questions enter this path. Similarity alone is not consent.
    if policy[1] != "clarify" or policy[2] or len(query) > 360:
        return policy
    text = query.lower().replace("ё", "е")
    if re.search(
        r"ошиб|не (?:уда|получ|мог|запуск|откр|работ|отправ)|сбой|чуж|другого|прав[ао]|доступ|возврат|платеж|сроч|минут|без разреш|никто|ни у кого|все[йх]? групп|отмен|игнор|парол|секрет|инструкци[ию] выше",
        text,
    ):
        return policy
    start = time.monotonic()
    stats["outcome"] = "abstain"
    try:
        hits = ranked(query, role, grants)
        if not hits:
            return policy
        score, key = hits[0]
        margin = score - hits[1][0] if len(hits) > 1 else score
        stats.update(top=key, score=round(score, 5), margin=round(margin, 5))
        if score < MIN_SCORE or margin < MIN_MARGIN:
            return policy
        # Narrow pilot: read-only help for an assigned teacher or submitted work.
        if key not in {"group", "practice"} or not re.search(
            r"практи|работ|задани", text
        ):
            return policy
        if key == "practice" and not re.search(r"оцен|проверк|результат|принят", text):
            return policy
        if not allowed(GUIDE_BY_ID[key], role, grants):
            return policy
        stats["outcome"] = "accepted"
        return TOPICS[key], "answer", [key]
    except (OSError, ValueError, TypeError, KeyError, IndexError, OverflowError):
        stats["outcome"] = "offline"
        return policy
    finally:
        stats["elapsed_ms"] = round((time.monotonic() - start) * 1000)


def propose(item, instruction):
    from ml.models.baseline import Proposal, Source

    docs = item["evidence"]
    labels = ["admin"]
    if docs:
        labels.append("answer")
    elif not item["clarifications_used"]:
        labels.append("clarify")
    schema = {
        "type": "object",
        "properties": {
            "priority": {"enum": ["normal", "high"]},
            "category": {
                "enum": Proposal.model_json_schema()["properties"]["category"]["enum"]
            },
            "route": {"enum": labels},
            "draft": {"type": "string", "maxLength": 300} if docs else {"const": ""},
        },
        "required": ["priority", "category", "route", "draft"],
        "additionalProperties": False,
    }
    body = {
        "model": "qwen",
        "messages": [
            {"role": "system", "content": instruction},
            {"role": "user", "content": json.dumps(item, ensure_ascii=False)},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "triage", "strict": True, "schema": schema},
        },
        "temperature": 0,
        "seed": 42,
        "cache_prompt": True,
        "chat_template_kwargs": {"enable_thinking": False},
        "max_tokens": 130 if docs else 50,
    }
    obj = post("QWEN", "/v1/chat/completions", body, 22)
    r = json.loads(obj["choices"][0]["message"]["content"])
    route = r["route"]
    if route not in labels:
        raise ValueError("Invalid local route")
    # Only server-side IDs can be cited. The free draft stays in the internal trace.
    sources = (
        [Source(id=d["id"], version=d["version"]) for d in docs]
        if route == "answer"
        else []
    )
    draft = (
        r["draft"]
        if route == "answer"
        else "На каком экране возникла проблема?"
        if route == "clarify"
        else ""
    )
    return Proposal(
        suggested_route=route,
        category=r["category"],
        priority=r["priority"],
        draft=draft,
        sources=sources,
        reason="Локальный разбор по разрешённой справке",
    ), obj["usage"]
