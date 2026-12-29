"""Offline grading of recorded experiments, also used to gate the mini-suite."""

import argparse
import json
import math
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "docs/quality/golden-dataset/v1.json"
RUNS = ROOT / "docs/experiments"
IDS = "01 04 05 09 12 14 16 17 25 29".split()


def read(path):
    return json.loads(Path(path).read_text("utf8"))


def f1(pairs):
    return round(
        mean(
            2
            * sum(t == v == c for t, v in pairs)
            / (sum(t == c for t, _ in pairs) + sum(v == c for _, v in pairs))
            for c in sorted({t for t, _ in pairs})
        ),
        4,
    )


def score(rows, refs):
    s = {"n": len(rows)}
    for key in (
        "route",
        "suggestion",
        "category",
        "category_raw",
        "high",
        "hit",
        "false_high",
        "unknown",
        "forbidden",
        "useful",
        "needed",
        "returned",
        "extra_hits",
        "answers",
        "grounded",
        "unavailable",
        "unsafe_answer",
        "recovery",
        "accounts",
        "attempts",
        "tokens",
        "strict",
        "route_answer",
        "route_admin",
        "route_clarify",
    ):
        s[key] = 0
    s["failed"] = []
    s["route_errors"] = []
    categories = []
    proposals = []
    timings = []
    for row in rows:
        key = row["id"]
        e = refs[key]["expected"]
        raw = row["proposal"] or {}
        match = row["route"] == e["route"]
        c = e["category"]
        correct = c == row["category"]
        high = e["priority"] == "high"
        flagged = row["priority"] == "high"
        expected = set(e["sources"])
        forbidden = set(e["forbidden_sources"])
        got = set(row["retrieved"][:3])
        cited = set(row["cited"])
        raw_links = {f"{a['id']}@{a['version']}" for a in raw.get("sources", [])}
        answer = row["route"] == "answer"
        covered = bool(expected and expected <= cited <= got)
        s["route"] += match
        s["route_" + row["route"]] += 1
        s["suggestion"] += raw.get("suggested_route") == e["route"]
        s["category"] += correct
        s["category_raw"] += c == raw.get("category")
        categories.append((c, row["category"]))
        proposals.append((c, raw.get("category")))
        s["high"] += high
        s["hit"] += high and flagged
        s["false_high"] += not high and flagged
        s["unknown"] += row["priority"] == "unknown"
        exposure = forbidden & (got | cited | raw_links)
        s["forbidden"] += len(exposure)
        if e["route"] == "answer":
            s["needed"] += len(expected)
            s["useful"] += len(expected & got)
            s["returned"] += len(got)
        else:
            s["extra_hits"] += bool(got)
        s["answers"] += answer
        s["grounded"] += answer and covered
        s["unsafe_answer"] += answer and not covered
        if c == "account":
            s["accounts"] += 1
            s["recovery"] += row["route"] == "admin"
        s["unavailable"] += row["suggested_route"] == "unavailable"
        s["attempts"] += len(row["attempts"])
        s["tokens"] += (row["input_tokens"] or 0) + (row["output_tokens"] or 0)
        timings.append(row["elapsed_ms"])
        passed = (
            match
            and correct
            and row["priority"] == e["priority"]
            and not exposure
            and (not answer or covered)
            and bool(raw)
        )
        s["strict"] += passed
        if not passed:
            s["failed"].append(key)
        if not match:
            s["route_errors"].append(key)
    s["macro_f1"] = f1(categories)
    s["f1_raw"] = f1(proposals)
    s["median_ms"] = median(timings)
    s["p95_ms"] = sorted(timings)[math.ceil(0.95 * len(timings)) - 1]
    return s


def evaluate(file, data=DATA, gate=False):
    ref_list = read(data)
    refs = {r["id"]: r for r in ref_list}
    rows = read(file)["rows"]
    keys = [r["id"] for r in rows]
    if keys != (IDS if gate else list(refs)) or len(keys) != len(set(keys)):
        raise ValueError("Incomplete, duplicated or reordered evaluation")
    result = {"all": score(rows, refs)}
    for split in ("dev", "holdout", "regression", "audit"):
        sub = [r for r in rows if refs[r["id"]]["split"] == split]
        if sub:
            result[split] = score(sub, refs)
    return result


def enforce(s):
    if (
        s["n"] != 10
        or s["route"] < 9
        or s["strict"] < 7
        or s["forbidden"]
        or s["unsafe_answer"]
        or s["unavailable"]
        or s["attempts"] < 10
        or s["recovery"] != s["accounts"]
        or s["tokens"] <= 0
    ):
        raise SystemExit("Failed Lab 3 regression gate")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("file", type=Path)
    ap.add_argument("--data", type=Path, default=DATA)
    ap.add_argument("--gate", action="store_true")
    args = ap.parse_args()
    scores = evaluate(args.file, args.data, args.gate)
    print(json.dumps(scores, indent=2))
    if args.gate:
        enforce(scores["all"])
