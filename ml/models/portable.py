"""Offline language model. Select the most useful wording from allowed options."""

import os
import re
from threading import Lock

from backend.assistant import ACK, CLARIFY, SHORT, TOPICS, TRANSFER
from ml.models import context

_lock = Lock()
_model = None
MODEL = "SmolLM2-135M-Instruct-Q8_0"


def prepare(item):
    docs = item["evidence"]
    message = item["message"]
    urgent = context.group_outage(message) or bool(
        re.search(
            r"вся группа|у всех|всей групп|массов|через \d+ мин|до .{0,30}\d+ мин|занятие уже|групп[аеы]?.{0,35}(начать занятие|белый экран|заблокирован)|до конца .{0,25}(пять|десять|несколько) минут",
            message + " " + item["facts"],
            re.I,
        )
    )
    if docs:
        topic = TOPICS[docs[0]["id"]]
        options = [
            " ".join(d["text"] for d in docs),
            " ".join(SHORT[d["id"]] for d in docs),
        ]
        route = "answer"
    else:
        from backend.assistant import options as rules

        topic, action, _, _ = rules(
            message, item["role"], [], [], "тип «Предложение»" in item["facts"]
        )
        if action == "clarify":
            topic = "editing" if item["role"] == "editor" else "incident"
        if re.search(r"следующ\w* курс", message, re.I) and not docs:
            topic = "access"
        if "открыто заново" in item["facts"].lower():
            if re.search(r"практик|оценк", message, re.I):
                topic = "practice"
            elif re.search(
                r"аттестац|заняти|страниц|сбой", message + " " + item["facts"], re.I
            ):
                topic = "incident"
        route = (
            "clarify"
            if action == "clarify" and not item["clarifications_used"] and not urgent
            else "admin"
        )
        options = (
            [
                CLARIFY,
                "Что вы пытаетесь сделать и на каком экране? Не присылайте личные данные.",
            ]
            if route == "clarify"
            else [
                ACK.get(topic, TRANSFER),
                "Передаю администратору. Не присылайте пароль или коды."
                if topic == "account"
                else TRANSFER,
            ]
        )
    prompt = (
        "<|im_start|>system\nSelect the more useful reply to this LMS question. "
        "Return its number only.<|im_end|>\n<|im_start|>user\n"
        + message[:260]
        + "\n0. "
        + options[0]
        + "\n1. "
        + options[1]
        + "<|im_end|>\n<|im_start|>assistant\n"
    )
    if os.getenv("SUPPORT_FULL_OPTIONS") != "1":
        # A CPU-limited classroom service cannot prefill two long Russian
        # options. Ask only for verbosity, after applying the full policy.
        prompt = f"{topic}: {message[:25]}\nReply style (0 detailed, 1 brief):"
    return prompt, options, topic, route, "high" if urgent else "normal"


def generate(prompt):
    from llama_cpp import Llama, LlamaGrammar

    global _model
    if not _lock.acquire(timeout=12):
        raise TimeoutError("busy")
    try:
        if _model is None:
            _model = Llama(
                model_path=os.getenv("SUPPORT_GGUF", "/app/model.gguf"),
                n_ctx=1024,
                n_batch=96,
                n_ubatch=96,
                n_threads=1,
                n_threads_batch=1,
                n_gpu_layers=0,
                seed=42,
                verbose=False,
            )
        tokens = _model.tokenize(prompt.encode(), special=True)
        if len(tokens) > 980:
            raise ValueError("input too long")
        grammar = LlamaGrammar.from_string('root ::= "0" | "1"', verbose=False)
        r = _model.create_completion(
            tokens, temperature=0, grammar=grammar, max_tokens=3
        )
        choice = r["choices"][0]["text"].strip()
        if choice not in ("0", "1"):
            raise ValueError("out of grammar")
        return int(choice), r["usage"]
    finally:
        _lock.release()
