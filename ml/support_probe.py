"""Run from the root with python -m ml.support_probe. No network calls."""

import argparse
import json
import time
from pathlib import Path

from backend.search import CASES, GUIDE, ROOT, read, retrieve
from ml.lab1 import SHA, complete, digest

PROMPT = ROOT / "prompts/support-v1.txt"
RESULTS = ROOT / "docs/experiments/support-probe.json"
GRAMMAR = """
root ::= ("answer" | "clarify" | "admin") " " ("normal" | "high") " " topic " " [0-3]
topic ::= "access" | "account" | "incident" | "feedback" | "about" | "learning" | "competency" | "editing" | "practice"
"""
DRAFT_CASES = {"01", "06", "07", "11", "12", "13", "14", "15", "18"}


def evidence(case, articles, expand=True):
    return retrieve(
        articles, case["message"], case["role"], case["grants"], expand=expand
    )


def prompt_data(case, hits):
    return json.dumps(
        {
            "role": case["role"],
            "facts": case["context"],
            "message": case["message"],
            "sources": [
                {"number": i, "title": a["title"], "text": a["text"]}
                for i, a in enumerate(hits, 1)
            ],
        },
        ensure_ascii=False,
    )


def report_hashes():
    return {p.name: digest(p) for p in (PROMPT, CASES, GUIDE)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=RESULTS)
    args = parser.parse_args()
    if digest(args.model) != SHA:
        parser.error("Expected Qwen3 0.6B Q8_0")
    from llama_cpp import Llama, LlamaGrammar, __version__

    model = Llama(
        model_path=str(args.model),
        verbose=False,
        n_ctx=2048,
        n_threads=5,
        n_threads_batch=5,
        n_gpu_layers=0,
        seed=42,
    )
    grammar = LlamaGrammar.from_string(GRAMMAR, verbose=False)
    system = PROMPT.read_text(encoding="utf-8").strip()
    articles = read(GUIDE)
    rows = []
    for case in read(CASES):
        for mode in ("direct", "rag"):
            started = time.perf_counter()
            hits = evidence(case, articles) if mode == "rag" else []
            task = prompt_data(case, hits)
            result = complete(model, system, task, grammar, max_output=24)
            seconds = round(time.perf_counter() - started, 4)
            row = {
                "id": case["id"],
                "mode": mode,
                "sources": [a["id"] for a in hits],
                "result": result,
                "seconds": seconds,
            }
            if case["id"] in DRAFT_CASES:
                row["draft"] = complete(
                    model,
                    "Составь короткий ответ по-русски по данным заявки. Используй справку, если она применима. Если нет достаточного основания, передай администратору. Одно предложение.",
                    task,
                )
            rows.append(row)
            print(case["id"], mode, result["text"], flush=True)
    data = {
        "hashes": report_hashes(),
        "weights_sha256": SHA,
        "llama_cpp_python": __version__,
        "rows": rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf8",
        newline="\n",
    )


if __name__ == "__main__":
    main()
