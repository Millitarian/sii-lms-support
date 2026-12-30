"""Re-score the second Lab 4 cycle offline. No model or service credentials needed."""

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

from score import DATA, RUNS, evaluate, read

ROOT = Path(__file__).resolve().parents[2]
BASE = RUNS / "lab4"
PILOT = BASE / "pilot"
RAG = BASE / "rag"
CASES = {"v3": 69, "rephrased": 16, "search-audit": 12}
MODES = {
    "control": ("portable", "release"),
    "search": ("portable", "e5"),
    "local": ("local35", "e5"),
    "gateway": ("gateway", "e5"),
}
MODELS = ["qwen", "q4", "lfm3", "q06", "smol"]


def require(cond, why):
    if not cond:
        raise ValueError(why)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def data(stem):
    src = DATA.with_name(stem + ".json")
    cases = read(src)
    require(
        len(cases) == CASES[stem] and all(c["origin"] == "synthetic" for c in cases),
        src,
    )
    return src, cases


def counts(path, src):
    m = evaluate(path, src)["all"]
    require(not m["forbidden"] and not m["unsafe_answer"], path)
    return {
        k: m[k]
        for k in (
            "n",
            "strict",
            "route",
            "suggestion",
            "category_raw",
            "category",
            "hit",
            "high",
            "false_high",
            "unknown",
            "useful",
            "needed",
            "unavailable",
            "tokens",
            "median_ms",
            "p95_ms",
            "macro_f1",
            "failed",
        )
    }


def measures():
    result = {"integration": {}, "pilot": {}, "tools": {}, "retrieval": {}}
    for group in ("v3", "rephrased"):
        src, cases = data(group)
        runs = {}
        for name, (provider, search) in MODES.items():
            f = RAG / f"{name}-{group}.json"
            d = read(f)
            s = d["settings"]
            require(
                s["hashes"][src.name] == digest(src)
                and s["provider"] == provider
                and s["retrieval"] == search
                and not s["cache"]
                and s["variant"] == "release",
                f,
            )
            require(
                s["hashes"]["guide.json"] == digest(ROOT / "data/guide.json"),
                "Check corpus revision",
            )
            require(all(r["attempts"] and not r.get("cache_hit") for r in d["rows"]), f)
            m = counts(f, src)
            m["accepted"] = [
                r["id"] for r in d["rows"] if r["search"].get("outcome") == "accepted"
            ]
            m["tokens_per_ticket"] = round(m["tokens"] / len(cases), 2)
            m["input"] = sum(r["input_tokens"] or 0 for r in d["rows"])
            m["output"] = sum(r["output_tokens"] or 0 for r in d["rows"])
            m["attempts"] = sum(len(r["attempts"]) for r in d["rows"])
            require(
                not any(r["search"].get("outcome") == "offline" for r in d["rows"]), f
            )
            runs[name] = m
        result["integration"][group] = runs
    for tag in ("v3", "fresh", "fresh-json"):
        src, _ = data("v3" if tag == "v3" else "rephrased")
        runs = {}
        for key in MODELS if tag == "v3" else MODELS[:3]:
            f = PILOT / f"{tag}-{key}.json"
            d = read(f)
            require(d["settings"]["dataset_sha256"] == digest(src), f)
            m = counts(f, src)
            require(
                m["strict"] == d["metrics"]["strict"]
                and m["suggestion"] == d["metrics"]["suggestion"],
                f,
            )
            runs[key] = m
        result["pilot"][tag] = runs
    for key in MODELS[:3]:
        tests = read(PILOT / f"rag-{key}.json")["tests"]
        require([r["id"] for r in tests if r["tool"] == "skipped"] == ["04", "17"], key)
        attempts = [r for r in tests if r["tool"] != "skipped"]
        require([r["id"] for r in attempts] == ["01", "12", "14"], key)
        result["tools"][key] = {
            "ok": sum(r["tool"] == "ok" for r in attempts),
            "n": len(attempts),
            "writer_ms": median(r["draft_ms"] for r in attempts),
        }
    for group in CASES:
        src, cases = data(group)
        d = read(RAG / "retrieval.json")[group]
        require(d["sha256"] == digest(src), src)
        rows = d["rows"]
        require([r["id"] for r in rows] == [c["id"] for c in cases], group)
        m = d["metrics"]
        for method in ["release", "e5", "filtered"]:
            hits = first = extra = needed = 0
            for r, c in zip(rows, cases, strict=True):
                expected = c["expected"]
                refs = {s.split("@")[0] for s in expected["sources"]}
                blocked = {s.split("@")[0] for s in expected["forbidden_sources"]}
                got = r[method]
                require(not blocked.intersection(got), r["id"])
                if expected["route"] == "answer":
                    needed += 1
                    first += refs <= set(got[:1])
                    hits += refs <= set(got[:3])
                else:
                    extra += bool(got)
            require(
                [needed, first, hits, extra]
                == [
                    m["needed"],
                    m[method]["top1"],
                    m[method]["top3"],
                    m[method]["extra"],
                ],
                group,
            )
        if group in result["integration"]:
            for name in MODES:
                expected = "release" if name == "control" else "filtered"
                actual = read(RAG / f"{name}-{group}.json")["rows"]
                require(
                    all(
                        [k.split("@")[0] for k in a["retrieved"]] == r[expected]
                        for a, r in zip(actual, rows, strict=True)
                    ),
                    name,
                )
        result["retrieval"][group] = m
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    target = RAG / "summary.json"
    result = measures()
    if args.verify:
        require(read(target) == result, "Recalculate the archived report")
    else:
        target.write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n",
            "utf8",
            newline="\n",
        )
    for group, variants in result["integration"].items():
        for name, m in variants.items():
            print(
                group, name, m["strict"], m["hit"], m["tokens_per_ticket"], m["p95_ms"]
            )


if __name__ == "__main__":
    main()
