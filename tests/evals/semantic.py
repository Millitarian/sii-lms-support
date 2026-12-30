"""Retrieve without a generative model. Compare lists and the filtered document policy."""

import argparse
import hashlib
import json
import os
import sys
from contextlib import ExitStack
from pathlib import Path
from statistics import median
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
os.environ.update(
    SUPPORT_VARIANT="release", SUPPORT_MODEL="portable", SUPPORT_RETRIEVAL="e5"
)
# ruff: noqa: E402
from collect import V1, case
from local_runtime import WEIGHTS, attach
from score import read

from backend.search import allowed
from ml.models import baseline, local_rag


def probe(inp):
    t = case(inp)
    msg = inp["message"]
    role, grants = t["role"], t["grants"]
    started = perf_counter()
    hits = local_rag.ranked(msg, role, grants)
    ms = round((perf_counter() - started) * 1000, 2)
    stats = {}
    final = baseline.payload(t, msg, False, stats)[0]["evidence"]
    if stats.get("outcome") == "offline":
        raise RuntimeError("Encoder unavailable")
    filtered = [a["id"] for a in final]
    # The supplement only runs on an empty set of required articles.
    original = [] if stats.get("outcome") == "accepted" else filtered
    if any(
        not allowed(baseline.GUIDE_BY_ID[k], role, grants)
        for k in filtered + [k for _, k in hits]
    ):
        raise RuntimeError("Scope violation")
    return {
        "release": original,
        "e5": [k for _, k in hits[:3]],
        "filtered": filtered,
        "search": stats,
        "ms": ms,
    }


def grade(rows, cases):
    if [r["id"] for r in rows] != [c["id"] for c in cases]:
        raise ValueError("Wrong order")
    required = {
        c["id"]: {k.split("@")[0] for k in c["expected"]["sources"]}
        for c in cases
        if c["expected"]["route"] == "answer"
    }
    positive = [r for r in rows if r["id"] in required]
    metrics = {
        "n": len(rows),
        "needed": len(required),
        "median_ms": median(r["ms"] for r in rows),
    }
    for method in ("release", "e5", "filtered"):
        metrics[method] = {
            "top1": sum(required[r["id"]] <= set(r[method][:1]) for r in positive),
            "top3": sum(required[r["id"]] <= set(r[method]) for r in positive),
            "extra": sum(bool(r[method]) for r in rows if r["id"] not in required),
            "missed": [
                r["id"] for r in positive if not required[r["id"]] <= set(r[method])
            ],
        }
    return metrics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    path = parser.parse_args().out
    if path.exists():
        raise FileExistsError(path)
    report = {
        "weights": WEIGHTS["e5"][1],
        "min_score": local_rag.MIN_SCORE,
        "min_margin": local_rag.MIN_MARGIN,
    }
    with ExitStack() as stack:
        attach(stack, "e5")
        for stem in ("v3", "rephrased", "search-audit"):
            src = V1.with_name(stem + ".json")
            cases = read(src)
            if not all(c["origin"] == "synthetic" for c in cases):
                raise ValueError("Synthetic only")
            rows = [{"id": c["id"], **probe(c["input"])} for c in cases]
            metrics = grade(rows, cases)
            print(stem, metrics)
            report[stem] = {
                "rows": rows,
                "metrics": metrics,
                "sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
            }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf8", newline="\n"
    )


if __name__ == "__main__":
    main()
