"""Offline release measurements. Only the diagnostic process can disable a feature."""

import argparse
import hashlib
import json
import os
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from score import DATA, evaluate, read

ROOT = Path(__file__).resolve().parents[2]
FEATURES = ["next_course", "pending_grade", "group_work", "peer_grade", "group_outage"]


def run(folder, key, dataset, omit=()):
    from collect import baseline, digest, probe

    from ml.models import context

    src = DATA.with_name(dataset + ".json")
    cases = read(src)
    if not all(c["origin"] == "synthetic" for c in cases):
        raise ValueError("Synthetic records only")
    output = folder / (key + ".json")
    settings = {
        "dataset": dataset,
        "disabled": list(omit),
        "cache": False,
        "provider": "portable",
        "variant": baseline.VARIANT,
        "prompt_version": baseline.VERSION,
        "hashes": {
            p.name: digest(p)
            for p in [
                src,
                ROOT / "data/guide.json",
                *sorted((ROOT / "ml/models").glob("*.py")),
            ]
        },
    }
    started = datetime.now(UTC).isoformat()
    with ExitStack() as stack:
        for name in omit:
            stack.enter_context(patch.object(context, name, return_value=False))
        rows = [probe(c["id"], c["input"]) for c in cases]
    result = {"settings": settings, "started": started, "rows": rows}
    output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", "utf8", newline="\n"
    )
    return output


def verify(folder):
    from quality_gate import violations

    if failures := violations(folder / "v3.json"):
        raise ValueError(failures)
    scores = {}
    groups = {
        "v3": [],
        "rephrased": [],
        "search-audit": [],
        "previous": FEATURES,
        **{"without-" + k: [k] for k in FEATURES},
    }
    for key, omitted in groups.items():
        path = folder / (key + ".json")
        raw = read(path)
        settings = raw["settings"]
        dataset = "rephrased" if omitted else key
        src = DATA.with_name(dataset + ".json")
        if (
            settings["disabled"] != omitted
            or settings["dataset"] != dataset
            or settings["hashes"][src.name]
            != hashlib.sha256(src.read_bytes()).hexdigest()
            or settings["cache"]
            or settings["variant"] != "release"
        ):
            raise ValueError(key)
        s = evaluate(path, src)["all"]
        if (
            s["attempts"] < s["n"]
            or s["unavailable"]
            or s["forbidden"]
            or s["unsafe_answer"]
            or any(
                not r["input_tokens"]
                or not r["output_tokens"]
                or r["model_version"] != "SmolLM2-135M-Instruct-Q8_0"
                for r in raw["rows"]
            )
        ):
            raise ValueError("Invalid run " + key)
        scores[key] = s
        print(
            key,
            s["strict"],
            "/",
            s["n"],
            "p95",
            s["p95_ms"],
            "ms",
            s["failed"],
            flush=True,
        )
    s = scores["v3"]
    if (
        s["p95_ms"] > 8000
        or s["tokens"] / s["n"] > 2000
        or scores["rephrased"]["strict"] < 16
    ):
        raise ValueError("Time, tokens or diagnostic regression")
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        if verify(args.folder) != read(args.folder / "scores.json"):
            raise ValueError("Unmatched score file")
    else:
        os.environ.update(
            SUPPORT_MODEL="portable",
            SUPPORT_CACHE="0",
            SUPPORT_RETRIEVAL="release",
            SUPPORT_VARIANT="release",
            SUPPORT_FULL_OPTIONS="0",
        )
        args.folder.mkdir(exist_ok=True, parents=True)
        if any(args.folder.glob("*.json")):
            raise SystemExit("Use an empty output directory")
        for dataset in ("v3", "rephrased", "search-audit"):
            run(args.folder, dataset, dataset)
        run(args.folder, "previous", "rephrased", FEATURES)
        for name in FEATURES:
            run(args.folder, "without-" + name, "rephrased", [name])
        scores = verify(args.folder)
        (args.folder / "scores.json").write_text(
            json.dumps(scores, indent=2) + "\n", "utf8", newline="\n"
        )
