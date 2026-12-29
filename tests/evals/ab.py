"""Replay paired experiments in clean interpreter processes on one dataset."""

import argparse
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

from score import DATA, RUNS, evaluate, read

TARGET = RUNS / "lab4"
V2 = DATA.with_name("v2.json")
V3 = DATA.with_name("v3.json")
EXPERIMENTS = [
    ("a_original", "original", "0"),
    ("b_search", "ranked", "0"),
    ("c_prompt", "prompt", "0"),
    ("d_lean", "lean", "0"),
    ("e_balanced", "balanced", "0"),
    ("f_full", "full", "0"),
    ("g_compact", "live", "0"),
    ("h_tool", "live", "1"),
    ("i_release", "release", "auto"),
]


def compare(folder):
    baseline_ids = [x["id"] for x in read(V2)]
    result = {}
    for name, _, _ in EXPERIMENTS:
        path = folder / (name + ".json")
        cfg = read(path)
        keys = [r["id"] for r in cfg["rows"]]
        assert keys[:53] == baseline_ids and cfg["settings"]["provider"] == "gateway"
        scores = evaluate(path, V3 if name == "i_release" else V2)["all"]
        fields = "n route strict category macro_f1 hit false_high useful needed returned unavailable p95_ms tokens".split()
        result[name] = {k: scores[k] for k in fields}
        print(name, result[name])
    return result


def cache_trial(folder):
    sys.path.insert(0, str(DATA.parents[3]))
    from backend.desk import ticket
    from ml.models import baseline
    from ml.tools import cache

    assert os.environ["SUPPORT_MODEL"] == "gateway" and baseline.VARIANT == "release"
    evidence = []
    for active in ("0", "1"):
        os.environ["SUPPORT_CACHE"] = active
        cache.clear()
        for i in range(3):
            for q in [
                "Что такое ТФ?",
                "Что такое ТД?",
                "Что такое траектория?",
                "Что такое Окели знания?",
            ]:
                uid = str(uuid.uuid4())
                r = baseline.analyze(ticket("anna", "Test"), q, False, uid)
                if r["route"] != "answer":
                    raise RuntimeError(f"Check route and provider for {uid}")
                evidence.append(
                    {
                        "id": q,
                        "request_id": uid,
                        "repeat": i,
                        "enabled": int(active),
                        "hit": r.get("cache_hit", False),
                        "route": r["route"],
                        "sources": r["sources"],
                        "text": r["text"],
                        "ms": r["elapsed_ms"],
                        "tokens": r["input_tokens"] + r["output_tokens"],
                    }
                )
    for a, b in zip(evidence[:12], evidence[12:], strict=True):
        assert all(a[k] == b[k] for k in ("id", "route", "text", "sources"))
    (folder / "cache.json").write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", "utf8", newline="\n"
    )
    for active in (0, 1):
        sub = [r for r in evidence if r["enabled"] == active]
        print(
            active, len(sub), sum(r["tokens"] for r in sub), sum(r["hit"] for r in sub)
        )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=TARGET)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--cache", action="store_true")
    args = ap.parse_args()
    if args.live:
        if args.out.resolve() == TARGET:
            raise SystemExit("Use --out with a new directory")
        args.out.mkdir(exist_ok=True, parents=True)
        for key, variant, tool in EXPERIMENTS:
            subprocess.run(
                [
                    sys.executable,
                    str(Path(__file__).with_name("collect.py")),
                    "--data",
                    str(V3 if key == "i_release" else V2),
                    "--out",
                    str(args.out / (key + ".json")),
                ],
                env={
                    **os.environ,
                    "SUPPORT_MODEL": "gateway",
                    "SUPPORT_VARIANT": variant,
                    "SUPPORT_TOOL": tool,
                    "SUPPORT_CACHE": "0",
                },
                check=True,
            )
    if args.cache or args.live:
        cache_trial(args.out)
    if not args.cache:
        compare(args.out)
