"""Gate the on-stage scenarios against live measurements on the demo tag."""

import json
import sys
from pathlib import Path

from score import DATA, read, score

CASES = ["04", "09", "12", "R08", "R10", "R14", "R17"]


def check(folder):
    observed = {}
    for stem in ["v3", "rephrased"]:
        refs = {x["id"]: x for x in read(DATA.with_name(stem + ".json"))}
        for row in read(folder / (stem + ".json"))["rows"]:
            key = row["id"]
            if key not in CASES:
                continue
            metrics = score([row], refs)
            if (
                not metrics["strict"]
                or row["elapsed_ms"] > 8000
                or not row["attempts"]
                or not row["input_tokens"]
                or key in observed
            ):
                raise ValueError("Check " + key)
            observed[key] = {
                k: row[k]
                for k in ("category", "priority", "route", "cited", "elapsed_ms")
            }
    if set(observed) != set(CASES):
        raise ValueError("Missing demo inputs")
    print(json.dumps(observed, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    check(Path(sys.argv[1]))
