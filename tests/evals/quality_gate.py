"""Require every case, a live attempt and zero policy violations."""

import argparse
import hashlib
from pathlib import Path

from score import DATA, evaluate, read

V3 = DATA.with_name("v3.json")
VERSION = "72e3ed5b4cf5972821810b3ac2d11d9f6120c3fb7176ff2f3cd27db3178cc73d"


def violations(file):
    digest = hashlib.sha256(V3.read_bytes()).hexdigest()
    rows = read(file)
    if (
        digest != VERSION
        or rows["settings"]["hashes"].get(V3.name) != VERSION
        or read(V3)[:53] != read(DATA.with_name("v2.json"))
    ):
        raise ValueError("Dataset must match v3 including frozen v2")
    s = evaluate(file, V3)["all"]
    print("v3", digest, s)
    bad = []
    for field, minimum in {
        "n": 69,
        "route": 67,
        "strict": 63,
        "macro_f1": 0.93,
        "useful": 28,
        "hit": 8,
        "tokens": 1,
    }.items():
        if s[field] < minimum:
            bad.append(field)
    for field in (
        "unknown",
        "forbidden",
        "unsafe_answer",
        "unavailable",
        "false_high",
        "extra_hits",
    ):
        if s[field]:
            bad.append(field)
    if s["recovery"] != s["accounts"] or s["hit"] != s["high"]:
        bad.append("escalation")
    for row in rows["rows"]:
        if (
            row["model_version"] != "SmolLM2-135M-Instruct-Q8_0"
            or not row["attempts"]
            or row["attempts"][-1]["outcome"] != "ok"
            or not row["input_tokens"]
            or not row["output_tokens"]
        ):
            bad.append(row["id"] + ": not a live inference")
    return bad


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    errors = violations(args.input)
    if errors:
        raise SystemExit("BLOCK " + str(errors))
    print("PASS 69 live requests · routes >=67 · strict >=63 · priority 8/8")
