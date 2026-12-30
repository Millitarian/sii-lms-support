"""Version 2. Rank concept groups for questions left ambiguous by literal matching."""

import re
from collections import Counter

from backend.assistant import GUIDE_BY_ID, TOPICS
from backend.search import allowed

# Distinct concept groups count once regardless of spelling or repetition.
CONCEPTS = {
    "functions": [
        r"действи",
        r"компетенц|профил|трудов",
        r"объедин|связан|групп|состо",
    ],
    "actions": [r"умени|навык", r"функци", r"нескольк|вход|учитыва"],
    "about": [r"отрасл|сфер|профил", r"площадк|платформ|специалист|готови"],
    "trajectory": [r"курс|модул", r"поряд|очеред|последоват|друг за друг|строг"],
    "pool": [
        r"вопрос|задани|банк",
        r"вес|навык|умени|действи",
        r"тест|проверк|банк|размещен",
    ],
    "practice": [
        r"работ|задани|файл",
        r"приня|получ|сдал",
        r"опять|заново|второй|повтор|еще раз|снова",
    ],
}


def rank(query):
    scores = Counter()
    for doc, groups in CONCEPTS.items():
        hits = sum(bool(re.search(p, query)) for p in groups)
        if hits == len(groups):
            scores[doc] = hits
    best = scores.most_common(2)
    if not best or (len(best) > 1 and best[0][1] == best[1][1]):
        return None
    return best[0][0]


def refine(query, role, grants, topic, rule, required):
    q = query.lower().replace("ё", "е")
    if (
        re.search(r"восстанов|вернут|откат", q)
        and re.search(r"верси|редакци|содержим", q)
        and not re.search(r"парол|аккаунт|почт", q)
    ):
        return "editing", "admin", []
    if topic == "other" and rule == "admin" and re.search(r"готов\w* специалист", q):
        if (
            not re.search(
                r"позов|перевед|нужен|оператор|администратор|человек|свяж|живой", q
            )
            and rank(q) == "about"
        ):
            return "about", "answer", ["about"]
    if required == ["actions"] and rank(q) == "functions":
        return "competency", "answer", ["functions"]
    if rule != "clarify":
        return topic, rule, required
    doc = rank(q)
    if not doc:
        return topic, rule, required
    if not allowed(GUIDE_BY_ID[doc], role, grants):
        return "access", "admin", []
    return TOPICS[doc], "answer", [doc]
