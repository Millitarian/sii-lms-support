"""Evaluate the frozen support probe without a model or network."""

from ml.support_probe import CASES, GUIDE, RESULTS, evidence, read, report_hashes


def evaluate(path=RESULTS):
    data = read(path)
    cases = read(CASES)
    articles = read(GUIDE)
    if data["hashes"] != report_hashes():
        raise ValueError("Check input versions before comparing results")
    scores = {}
    for expanded in [False, True]:
        ranking = [
            (
                c["expected"]["source"],
                [h["id"] for h in evidence(c, articles, expanded)],
            )
            for c in cases
        ]
        scores["expanded" if expanded else "literal"] = {
            "answerable": sum(bool(g) for g, _ in ranking),
            "top1": sum(g in hits[:1] for g, hits in ranking),
            "top3": sum(g in hits for g, hits in ranking),
            "hits_for_answerable": sum(len(h) for g, h in ranking if g),
            "negative_with_hits": sum(bool(h) for g, h in ranking if not g),
        }
    for mode in ("direct", "rag"):
        rows = [r for r in data["rows"] if r["mode"] == mode]
        pairs = list(zip(cases, rows, strict=True))
        if any(c["id"] != r["id"] for c, r in pairs):
            raise ValueError("Case id mismatch")
        parsed = [(c["expected"], r["result"]["text"].split()) for c, r in pairs]
        scores[mode] = {
            "cases": len(cases),
            **{
                k: sum(g[k] == p[i] for g, p in parsed)
                for i, k in enumerate(("route", "priority", "category"))
            },
            "high_detected": sum(g["priority"] == p[1] == "high" for g, p in parsed),
            "high_expected": sum(g["priority"] == "high" for g, p in parsed),
            "tokens": sum(r["result"]["input"] + r["result"]["output"] for r in rows),
            "p95_seconds": sorted(r["seconds"] for r in rows)[
                (95 * len(rows) - 1) // 100
            ],
        }
    return scores


if __name__ == "__main__":
    for method, scores in evaluate().items():
        print(method, scores)
