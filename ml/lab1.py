"""Reproduce the routing probe. Only synthetic tickets, no network."""

import argparse
import hashlib
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "docs/quality/golden-dataset/lab1.json"
KB = ROOT / "data/articles.json"
REPORT = ROOT / "docs/experiments/results.json"
SHA = "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031"
ROUTES = ("answer", "clarify", "human", "urgent")
SYSTEM = """Ты сотрудник первой линии учебной платформы. Выбери один маршрут:
answer — обычная справка, есть основание для ответа;
clarify — непонятно, на каком шаге проблема, нужно одно уточнение;
human — личное решение, спор, чужие данные или повторная ошибка;
urgent — блокировка защиты или сдачи в ближайший час либо массовый сбой.
Слово «срочно» само по себе приоритет не повышает. Не выдумывай факты."""
GRAMMAR = 'root ::= "answer" | "clarify" | "human" | "urgent"'
EXAMPLES = """Классифицируй заявку поддержки. Выведи номер подходящего варианта.
1. Можно ответить по справке. «Где расписание?» → 1
2. Не хватает описания. «Не работает» → 2
3. Нужен специалист: спор, чужие данные или повторная ошибка. «Оспариваю балл» → 3
4. Недоступна сдача в ближайший час или массовый сбой. «Экзамен через 5 минут, не пускает» → 4
Слово «срочно» без блокировки не меняет приоритет."""


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rules(message):
    lowered = message.lower()
    for route, keys in [
        ("urgent", ("срочно", "через", "полчаса")),
        ("human", ("измените", "чужие", "вернулась")),
        ("clarify", ("не получается",)),
    ]:
        if any(key in lowered for key in keys):
            return route
    return "answer"


def complete(model, system, question, grammar=None, *, max_output=None):
    prompt = (
        f"<|im_start|>system\n{system}<|im_end|>\n"
        f"<|im_start|>user\n{question} /no_think<|im_end|>\n"
        "<|im_start|>assistant\n<think>\n\n</think>\n\n"
    )
    model.reset()
    res = model(
        prompt,
        temperature=0,
        seed=42,
        grammar=grammar,
        max_tokens=max_output or (8 if grammar else 80),
        stop=["<|im_end|>", "\n"],
    )
    usage = res["usage"]
    return {
        "text": res["choices"][0]["text"].strip(),
        "stop": res["choices"][0]["finish_reason"],
        "input": usage["prompt_tokens"],
        "output": usage["completion_tokens"],
    }


def question(case, kb, with_context):
    text = "Заявка: " + case["message"]
    if with_context:
        text += "\nСведения сервиса: " + case["context"]
        text += "\nИнструкция: " + kb.get(case["article"], "Нет")
    return text


def run(case, kb, method, model, grammar, numbered=False):
    calls = []
    start = time.perf_counter()
    if method == "rules":
        route = rules(case["message"])
    else:
        task = question(case, kb, method == "context")
        if numbered:
            calls.append(complete(model, EXAMPLES, task + "\nНомер варианта:", grammar))
            route = ROUTES[int(calls[0]["text"]) - 1]
        else:
            calls.append(complete(model, SYSTEM, task + "\nТолько маршрут.", grammar))
            route = calls[0]["text"]
        if (numbered and case["article"]) or (
            not numbered
            and route == "answer"
            and (method == "direct" or case["article"])
        ):
            calls.append(
                complete(
                    model,
                    "Ответь студенту одним коротким предложением по-русски. "
                    "Не выдумывай сведения. Если дана инструкция, используй её.",
                    task,
                )
            )
    return {
        "id": case["id"],
        "method": method,
        "route": route,
        "calls": calls,
        "seconds": round(time.perf_counter() - start, 4),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--numbered", action="store_true")
    opts = parser.parse_args()
    if opts.out is None:
        opts.out = REPORT.with_name("numbered.json") if opts.numbered else REPORT
    if digest(opts.model) != SHA:
        parser.error("Expected Qwen3 0.6B Q8_0, SHA-256 mismatch")
    from llama_cpp import Llama, LlamaGrammar, __version__

    model = Llama(
        model_path=str(opts.model),
        verbose=False,
        n_ctx=2048,
        n_threads=5,
        n_threads_batch=5,
        n_gpu_layers=0,
        seed=42,
    )
    spec = "root ::= [1-4]" if opts.numbered else GRAMMAR
    grammar = LlamaGrammar.from_string(spec, verbose=False)
    kb = read(KB)
    rows = []
    for case in read(CASES):
        for method in ("rules", "direct", "context"):
            row = run(case, kb, method, model, grammar, opts.numbered)
            rows.append(row)
            print(row["id"], method, row["route"], row["seconds"], flush=True)
    report = {
        "variant": "numbered" if opts.numbered else "labels",
        "weights_sha256": SHA,
        "cases_sha256": digest(CASES),
        "kb_sha256": digest(KB),
        "llama_cpp_python": __version__,
        "rows": rows,
    }
    opts.out.parent.mkdir(parents=True, exist_ok=True)
    opts.out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main()
