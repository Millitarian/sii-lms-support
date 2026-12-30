"""Run live requests without exposing expected outcomes to the analyzer."""

import argparse
import hashlib
import json
import os
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
# ruff: noqa: E402

from backend.assistant import GUIDE_BY_ID
from ml.models import baseline
from ml.tracing.spans import scrub

V1 = ROOT / "docs/quality/golden-dataset/v1.json"
MINI = "01 04 05 09 12 14 16 17 25 29".split()


def digest(p):
    return hashlib.sha256((ROOT / p).read_bytes()).hexdigest()


def case(inp):
    history = [{"author": "assistant", "text": part} for part in inp["history"]]
    return dict(
        messages=history,
        route=None,
        **{
            k: inp[k]
            for k in ("facts", "role", "grants", "kb_state", "reopened", "clarified")
        },
    )


def probe(key, inp):
    t = case(inp)
    msg = inp["message"]
    diagnostics = {}
    uid = str(uuid.uuid4())
    result = baseline.analyze(t, msg, False, uid, diagnostics=diagnostics)
    result["request_id"] = uid
    result["id"] = key
    result.update(diagnostics)
    result["cited"] = [
        s + "@" + str(GUIDE_BY_ID[s]["version"]) for s in result.pop("sources")
    ]
    for field in ("text", "reason", "proposal"):
        if result.get(field):
            result[field] = json.loads(scrub(result[field]))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mini", action="store_true")
    parser.add_argument("--data", type=Path, default=V1)
    args = parser.parse_args()
    provider = os.environ["SUPPORT_MODEL"]
    assert provider in ("gateway", "portable", "local35")
    rows = json.loads(args.data.read_text("utf8"))
    if args.data.resolve() == V1:
        assert (
            digest(V1)
            == json.loads(
                (ROOT / "docs/experiments/lab2-results.json").read_text("utf8")
            )["hashes"]["v1.json"]
        )
    assert all(r["origin"] == "synthetic" for r in rows)
    inputs = [(r["id"], r["input"]) for r in rows if not args.mini or r["id"] in MINI]
    assert len(inputs) == len({k for k, _ in inputs})
    files = [
        args.data,
        "data/guide.json",
        baseline.PROMPT_PATH,
        "ml/models/baseline.py",
        "ml/models/rank.py",
        "ml/models/context.py",
        "ml/models/local_rag.py",
        "ml/tools/reader.py",
        "ml/tools/cache.py",
        "ml/models/portable.py",
        "backend/assistant.py",
        "backend/search.py",
    ]
    params = {
        "variant": baseline.VARIANT,
        "tool_policy": os.getenv(
            "SUPPORT_TOOL", "auto" if baseline.VARIANT == "release" else "1"
        ),
        "tool": os.getenv("SUPPORT_TOOL", "1") == "1"
        and baseline.VARIANT in ("live", "full", "release"),
        "cache": os.getenv("SUPPORT_CACHE", "1") == "1"
        and baseline.VARIANT in ("live", "full", "release"),
        "provider": provider,
        "retrieval": os.getenv("SUPPORT_RETRIEVAL", "release"),
        "compact_options": provider == "portable"
        and os.getenv("SUPPORT_FULL_OPTIONS") != "1",
        "mini": args.mini,
        "temperature": 0,
        "hashes": {
            str(p).replace(chr(92), "/").split("/")[-1]: digest(p) for p in files
        },
    }
    out = args.out
    report = (
        json.loads(out.read_text("utf8"))
        if out.exists()
        else {"settings": params, "started": datetime.now(UTC).isoformat(), "rows": []}
    )
    if params != report["settings"] or [r["id"] for r in report["rows"]] != [
        k for k, _ in inputs[: len(report["rows"])]
    ]:
        raise ValueError("Choose a new results path for this configuration")
    for key, inp in inputs[len(report["rows"]) :]:
        r = probe(key, inp)
        report["rows"].append(r)
        tmp = out.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            "utf8",
            newline="\n",
        )
        tmp.replace(out)
        print(key, r["route"], r["model_version"], r["elapsed_ms"], flush=True)
        if r["attempts"] and r["attempts"][-1]["outcome"] == "PermissionError":
            raise SystemExit("Service denied the request")
    print("Completed", provider, len(report["rows"]))


if __name__ == "__main__":
    main()
