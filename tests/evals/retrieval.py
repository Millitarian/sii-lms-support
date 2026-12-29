"""Measure only retrieval. No LLM, browser or access to expected labels at query time."""

import json
import os
import sys
from pathlib import Path

from collect import V1, case
from score import RUNS, read

sys.path.insert(0, str(V1.parents[3]))
from ml.models.baseline import payload  # noqa: E402


def measure(variant):
    from ml.models import baseline

    baseline.VARIANT = variant
    os.environ["SUPPORT_VARIANT"] = variant
    rows = []
    for sample in read(V1.with_name("v2.json")):
        user = sample["input"]
        context, _ = payload(case(user), user["message"], False)
        ids = [f"{d['id']}@{d['version']}" for d in context["evidence"]]
        expected = sample["expected"]
        rows.append(
            {
                "id": sample["id"],
                "expected": expected["sources"],
                "found": ids,
                "forbidden": sorted(set(ids) & set(expected["forbidden_sources"])),
            }
        )
    totals = {
        "needed": sum(len(r["expected"]) for r in rows),
        "returns": sum(len(r["found"]) for r in rows),
        "hits": sum(len(set(r["expected"]) & set(r["found"])) for r in rows),
        "no_article": sum(not r["expected"] for r in rows),
        "spurious": sum(1 for r in rows if r["found"] and not r["expected"]),
        "forbidden": sum(len(r["forbidden"]) for r in rows),
    }
    print(variant, totals, [r["id"] for r in rows if r["found"] != r["expected"]])
    return {"metrics": totals, "rows": rows}


if __name__ == "__main__":
    result = {variant: measure(variant) for variant in ["original", "ranked"]}
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else RUNS / "lab4/retrieval.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", "utf8", newline="\n"
    )
