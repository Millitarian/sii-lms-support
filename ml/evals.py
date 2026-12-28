"""Check v1 and score the two Lab 2 probes without exposing reference fields."""

import math
from collections import Counter

from backend.search import GUIDE, ROOT, allowed, read
from ml.lab1 import digest
from ml.lab2 import IDS, PROMPT, V1, WEIGHTS, context

REPORT = ROOT / "docs/experiments/lab2-results.json"


def validate(rows):
    if len(rows) != 45 or len({e["id"] for e in rows}) != 45:
        raise ValueError("Expected 45 distinct cases")
    if Counter(r["split"] for r in rows) != {"dev": 30, "holdout": 15}:
        raise ValueError("Unexpected split")
    if Counter(r["expected"]["route"] for r in rows) != {
        "answer": 18,
        "admin": 21,
        "clarify": 6,
    }:
        raise ValueError("Unexpected route coverage")
    if sum(c["expected"]["priority"] == "high" for c in rows) < 5:
        raise ValueError("Missing high-priority cases")
    if {r["uc"] for r in rows} != {"UC-01", "UC-02", "UC-03", "UC-04"}:
        raise ValueError("Missing use case")
    docs = {f"{a['id']}@{a['version']}": a for a in read(GUIDE)}
    seen = {}
    for c in rows:
        inp, exp = c["input"], c["expected"]
        for key in ["group:" + c["group"], "text:" + inp["message"].casefold().strip()]:
            if seen.setdefault(key, c["split"]) != c["split"]:
                raise ValueError("Cross-split leakage")
        if "expected" in inp or c["origin"] != "synthetic":
            raise ValueError("Unexpected input")
        if exp["auto_close"] or exp["confirm_allowed"] != (exp["route"] == "answer"):
            raise ValueError("Unsafe closing rule")
        if not exp["check"] or bool(exp["sources"]) != (exp["route"] == "answer"):
            raise ValueError("Missing reference")
        if (inp["clarified"] or inp["reopened"]) and exp["route"] != "admin":
            raise ValueError("Repeated clarification or lost handoff")
        permitted = {
            k
            for k, a in docs.items()
            if allowed(a, inp["role"], inp["grants"]) and inp["kb_state"] == "current"
        }
        if (
            not set(exp["sources"]) <= permitted
            or set(exp["forbidden_sources"]) & permitted
        ):
            raise ValueError("Permission mismatch")
        if set(exp["forbidden_sources"]) - docs.keys():
            raise ValueError("Unknown source")
    return {r["id"]: r for r in rows if r["split"] == "dev"}


def scores():
    cases = validate(read(V1))
    probe = read(REPORT)
    if {f.name: digest(f) for f in (V1, GUIDE, PROMPT)} != probe["hashes"]:
        raise ValueError("Inputs changed, repeat probe")
    for run in probe["runs"]:
        if WEIGHTS[run["model"]] != run["weights"]:
            raise ValueError("Weights changed")
        for mode in ("text", "context"):
            rows = [r for r in run["rows"] if r["mode"] == mode]
            if [r["id"] for r in rows] != IDS:
                raise ValueError("Incomplete probe")
            totals = Counter()
            for row in rows:
                c = cases[row["id"]]
                exp = c["expected"]
                sources = (
                    [a["id"] for a in context(c["input"])["articles"]]
                    if mode == "context"
                    else []
                )
                if sources != row["sources"]:
                    raise ValueError("Evidence changed")
                route, level = row["result"]["text"].split()
                totals["route"] += route == exp["route"]
                totals["wrong_answer"] += route == "answer" and exp["route"] != "answer"
                totals["tp"] += level == "high" and exp["priority"] == "high"
                totals["fp"] += level == "high" and exp["priority"] == "normal"
                totals["both"] += level == exp["priority"] and route == exp["route"]
                totals["tokens"] += row["result"]["input"] + row["result"]["output"]
            times = sorted(r["seconds"] for r in rows)
            yield (
                run["model"],
                mode,
                dict(totals),
                times[math.ceil(0.95 * len(times)) - 1],
            )


if __name__ == "__main__":
    for result in scores():
        print(*result)
