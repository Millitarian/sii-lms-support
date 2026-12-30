"""Narrow refinements for first-turn Russian LMS questions in the CPU release."""

import re

from backend.assistant import GUIDE_BY_ID, TOPICS
from backend.search import allowed


def group_outage(text):
    q = text.casefold().replace("ё", "е")
    return bool(
        re.search(r"ни у кого|никто|ни один", q)
        and re.search(r"групп|студент|ученик|слушател", q)
        and re.search(r"не (?:запуска|мож|открыва|работа|загружа|вход)|завис|сбой", q)
    )


def peer_grade(q):
    return re.search(
        r"однокурсник|сокурсник|друг\w+ учащ|одногруппник", q
    ) and re.search(r"балл|оценк|результат", q)


def next_course(q):
    return (
        "курс" in q
        and re.search(r"идет (?:сразу )?за|после (?:эт|текущ)|следом за", q)
        and re.search(r"недоступ|закрыт|заблокирован|не открыва", q)
        and not re.search(
            r"ошиб|сбой|групп|у всех|не работа|завис|экран|массов|минут|дайте|измен|снять|чуж|откройте",
            q,
        )
    )


def group_work(q):
    return (
        "групп" in q
        and re.search(r"присла|сданн|отправлен", q)
        and re.search(r"практи|работ|задани", q)
        and re.search(r"где|посмотр|найт|искать", q)
    )


def pending_grade(q):
    return (
        re.search(r"отправлен|на проверке|сдано", q)
        and re.search(r"задани|практи|работ", q)
        and re.search(r"балл|оценк|проверя", q)
    )


def adjust(text, role, grants, policy):
    q = text.casefold().replace("ё", "е")
    topic, rule, _ = policy
    if rule == "admin" and topic not in {"incident", "access"}:
        return policy
    if group_outage(q):
        return "incident", "admin", []
    if peer_grade(q):
        return "access", "admin", []
    if (rule == "clarify" or topic == "incident") and next_course(q):
        # A lock can explain ordinary access failures only if confirmed by the LMS.
        key = "order"
    elif rule == "clarify" and group_work(q):
        key = "group"
    elif rule == "clarify" and pending_grade(q):
        key = "practice"
    else:
        return policy
    if not allowed(GUIDE_BY_ID[key], role, grants):
        return "access", "admin", []
    return TOPICS[key], "answer", [key]
