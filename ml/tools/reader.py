"""Single read capability. Only application code supplies a scope or a repository."""

from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
from time import monotonic

from pydantic import BaseModel, ConfigDict, Field

from backend.assistant import GUIDE_BY_ID
from backend.search import allowed
from ml.tracing.spans import scrub, tracer

_workers = ThreadPoolExecutor(max_workers=4, thread_name_prefix="kb_read")
_slots = BoundedSemaphore(4)


class Lookup(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z_]+$")
    version: int = Field(ge=1)


CONTRACT = {
    "type": "function",
    "function": {
        "name": "get_article",
        "description": "Прочитать одну разрешённую опубликованную статью. Укажи её id и version из списка.",
        "parameters": Lookup.model_json_schema(),
    },
}


def get_article(
    args, *, role, grants, permitted, request_id, timeout=0.35, read=GUIDE_BY_ID.get
):
    """Return one canonical document or fail closed, even on a slow adapter."""
    start = monotonic()
    with tracer.start_as_current_span(
        "support.get_article", record_exception=False, set_status_on_exception=False
    ) as span:
        span.set_attributes(
            {
                "request_id": str(request_id),
                "attempt": 1,
                "model": "get_article",
                "version": "kb-read-v1",
                "prompt": "{}",
                "outcome": "denied",
            }
        )
        try:
            q = Lookup.model_validate(args)
            span.set_attribute("prompt", scrub(q.model_dump()))
            canonical = GUIDE_BY_ID.get(q.id)
            if (
                not canonical
                or (q.id, q.version) not in permitted
                or q.version != canonical["version"]
                or not allowed(canonical, role, grants)
            ):
                raise PermissionError("Article unavailable")
            if not _slots.acquire(blocking=False):
                raise TimeoutError("Reader busy")
            try:
                future = _workers.submit(read, q.id)
            except Exception:
                _slots.release()
                raise
            future.add_done_callback(lambda _: _slots.release())
            doc = future.result(timeout=timeout)
            if doc != canonical:
                raise PermissionError("Changed article")
            result = {k: doc[k] for k in ("id", "version", "text")}
            span.set_attributes({"completion": scrub(result), "outcome": "ok"})
            return result
        except TimeoutError:
            span.set_attribute("outcome", "timeout")
            raise
        finally:
            span.set_attribute("ms", round((monotonic() - start) * 1000))


def select(item, request_id, send, attempts):
    """Ask the gateway model for a native function call before providing article text."""
    import json

    candidates = [
        {"id": d["id"], "version": d["version"], "title": GUIDE_BY_ID[d["id"]]["title"]}
        for d in item["evidence"]
    ]
    request = {"question": item["message"], "available": candidates}
    body = {
        "messages": [
            {
                "role": "system",
                "content": "Запроси подходящую статью инструментом get_article. Передавай только id и version из списка.",
            },
            {"role": "user", "content": json.dumps(request, ensure_ascii=False)},
        ],
        "temperature": 0,
        "max_tokens": 128,
        "tools": [CONTRACT],
        "tool_choice": {"type": "function", "function": {"name": "get_article"}},
        "chat_template_kwargs": {"enable_thinking": False},
    }
    start = monotonic()
    stats = {
        "step": "select",
        "attempt": 1,
        "input": 0,
        "output": 0,
        "outcome": "error",
    }
    attempts.append(stats)
    with tracer.start_as_current_span(
        "support.select", record_exception=False, set_status_on_exception=False
    ) as span:
        span.set_attributes(
            {
                "request_id": str(request_id),
                "attempt": 1,
                "model": "gateway.tool_choice",
                "prompt": scrub(request),
                "version": "kb-read-v1",
            }
        )
        try:
            msg, usage = send(body, request_id)
            stats.update(
                input=int(usage.get("prompt_tokens") or 0),
                output=int(usage.get("completion_tokens") or 0),
            )
            calls = msg.get("tool_calls", [])
            if len(calls) != 1 or calls[0]["function"]["name"] != "get_article":
                raise ValueError("Expected one read call")
            raw = calls[0]["function"]["arguments"]
            obj = Lookup.model_validate_json(raw)
            span.set_attribute("completion", scrub(obj.model_dump()))
            stats["outcome"] = "ok"
            return obj.model_dump()
        finally:
            stats["ms"] = round((monotonic() - start) * 1000)
            span.set_attributes(stats)
