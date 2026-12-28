"""Run a paired, deterministic CPU probe over development inputs only."""

import argparse
import json
import time
from pathlib import Path

from backend.search import GUIDE, ROOT, read, retrieve
from ml.lab1 import SHA, complete, digest

WEIGHTS = {
    "0.6B": SHA,
    "1.7B": "061b54daade076b5d3362dac252678d17da8c68f07560be70818cace6590cb1a",
}
V1 = ROOT / "docs/quality/golden-dataset/v1.json"
PROMPT = ROOT / "prompts/lab2.txt"
GRAMMAR = 'root ::= ("answer" | "clarify" | "admin") " " ("normal" | "high")'
IDS = "01 06 14 17 22 25 24 26 03 10 12 21 04 15 16 28".split()


def context(inp):
    hits = (
        retrieve(read(GUIDE), inp["message"], inp["role"], inp["grants"])
        if inp["kb_state"] == "current"
        else []
    )
    return {
        **inp,
        "articles": [
            {"id": a["id"], "version": a["version"], "text": a["text"]} for a in hits
        ],
    }


def run(folder, name, cases):
    from llama_cpp import Llama, LlamaGrammar, __version__

    path = folder / f"Qwen3-{name}-Q8_0.gguf"
    if digest(path) != WEIGHTS[name]:
        raise ValueError(f"Unexpected weights for {name}")
    model = Llama(
        model_path=str(path),
        n_ctx=2048,
        n_threads=5,
        n_threads_batch=5,
        n_gpu_layers=0,
        seed=42,
        verbose=False,
    )
    grammar = LlamaGrammar.from_string(GRAMMAR, verbose=False)
    prompt = PROMPT.read_text(encoding="utf-8").strip()
    rows = []
    for key in IDS:
        inp = cases[key]
        for mode, item in (
            ("text", {"message": inp["message"]}),
            ("context", context(inp)),
        ):
            started = time.perf_counter()
            result = complete(
                model,
                prompt,
                json.dumps(item, ensure_ascii=False),
                grammar,
                max_output=12,
            )
            rows.append(
                {
                    "id": key,
                    "mode": mode,
                    "sources": [a["id"] for a in item.get("articles", [])],
                    "result": result,
                    "seconds": round(time.perf_counter() - started, 4),
                }
            )
        print(name, key, rows[-1]["result"]["text"], flush=True)
    model.close()
    return {
        "model": name,
        "weights": WEIGHTS[name],
        "runtime": __version__,
        "rows": rows,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    cases = {c["id"]: c["input"] for c in read(V1) if c["split"] == "dev"}
    report = {"hashes": {f.name: digest(f) for f in (V1, GUIDE, PROMPT)}, "runs": []}
    for name in WEIGHTS:
        report["runs"].append(run(args.weights, name, cases))
        args.out.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            "utf8",
            newline="\n",
        )


if __name__ == "__main__":
    main()
