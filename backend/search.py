"""Small, offline retrieval baseline for the synthetic support corpus."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "data/guide.json"
CASES = ROOT / "docs/quality/golden-dataset/support.json"
ROLES = {"student", "teacher", "editor"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def allowed(article, role, grants):
    if role not in ROLES:
        return False
    if article["roles"] and role not in article["roles"]:
        return False
    return not article["requires"] or article["requires"] in grants


def words(value):
    stop = set(
        "и в на как почему что это означает для где еще уже мне здесь меня такое этой есть при нет или их его она они эту этом все чем сразу только пока из так этом во до ему этим мои".split()
    )
    return {
        w
        for w in re.findall(r"[а-яa-z0-9]+", value.casefold().replace("ё", "е"))
        if len(w) >= 2 and w not in stop
    }


def retrieve(articles, message, role, grants, *, expand=True, limit=3):
    """Role and scoped permissions come from a trusted fixture, never from a message."""
    query = words(message)
    ranked = []
    for article in articles:
        if not allowed(article, role, grants):
            continue
        title = words(article["title"])
        content = words(article["text"])
        aliases = words(" ".join(article["aliases"])) if expand else set()
        score = 3 * len(title & query) + len(content & query) + 2 * len(aliases & query)
        if score:
            ranked.append((score, article))
    ranked.sort(key=lambda hit: (-hit[0], hit[1]["id"]))
    return [doc for _, doc in ranked[:limit]]
