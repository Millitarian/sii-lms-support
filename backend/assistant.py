"""Local chat. Only server-approved phrases and permitted citations can be sent."""

import json
import os
import re
from urllib.request import Request, urlopen

from backend.search import GUIDE, allowed, read, retrieve

GUIDE_BY_ID = {a["id"]: a for a in read(GUIDE)}
USE_MODEL = os.getenv("SUPPORT_MODEL") == "qwen"
TRANSFER = "Передаю обращение администратору. Продолжить переписку можно здесь."
CLARIFY = "Расскажите чуть подробнее. Что вы хотели сделать, на каком экране и что произошло? Не присылайте личные данные."
ACK = {
    "account": "Восстановлением доступа занимается администратор. Передаю ему ваше обращение. Не присылайте пароль или коды подтверждения.",
    "incident": "Передаю сообщение о сбое администратору. Здесь можно дополнить описание ошибки.",
    "feedback": "Спасибо за идею! Предложение сохранено и передано администраторам на рассмотрение.",
    "access": "Доступ должен проверить администратор. Передаю ему ваше обращение.",
}
TOPICS = {
    "order": "access",
    "trajectory": "learning",
    "practice": "practice",
    "about": "about",
    "functions": "competency",
    "actions": "competency",
    "group": "practice",
    "draft": "editing",
    "pool": "editing",
}
SHORT = {
    "functions": "ТФ — трудовая функция. Она объединяет связанные трудовые действия.",
    "actions": "ТД — трудовое действие. Это конкретное умение, которое оценивают в тесте или практике.",
    "trajectory": "Курс состоит из материалов и заданий по теме. Траектория объединяет несколько курсов, иногда в заданном порядке.",
    "about": "«Окели знания» — платформа дистанционного обучения в области распределительных электрических сетей.",
    "group": "В кабинете преподавателя выберите свою группу, откройте нужную практику и работы участников.",
    "practice": "Работа получена. Дождитесь публикации результата, повторная загрузка не нужна.",
    "draft": "Студенты видят опубликованную версию курса. Правки в черновике станут видны после публикации.",
    "pool": "Задайте действия и вес при размещении вопроса в пуле. Сам вопрос хранится в банке.",
    "order": "Завершите обязательные шаги предыдущего курса и снова откройте следующий курс.",
}


def model_reply(history, message, choices, priorities):
    """Constrain Qwen's reply to the applicable responses. No tools or arbitrary URLs."""
    prefixes = " | ".join(json.dumps(p + " ") for p in priorities)
    replies = " | ".join(json.dumps(str(i)) for i in range(len(choices)))
    grammar = f"root ::= ({prefixes}) ({replies})"
    variants = "\n".join(f"{i}. {choice}" for i, choice in enumerate(choices))
    prompt = (
        "<|im_start|>system\nТы помощник «Окели знания». Выбери лучший ответ на последнее "
        "сообщение с учётом переписки. Верни срочность и номер ответа. Обозначь high только "
        "для массового сбоя или срыва ближайшего срока, иначе normal. Допустимые ответы\n"
        f"{variants}<|im_end|>\n"
    )
    for item in [*history[-3:], {"author": "user", "text": message}]:
        role = "user" if item["author"] == "user" else "assistant"
        text = item["text"][:450].replace("<|", "")
        prompt += f"<|im_start|>{role}\n{text}<|im_end|>\n"
    prompt += "<|im_start|>assistant\n<think>\n\n</think>\n\n"
    req = Request(
        "http://model:8080/completion",
        data=json.dumps(
            {
                "prompt": prompt,
                "grammar": grammar,
                "temperature": 0,
                "n_predict": 8,
                "cache_prompt": True,
            }
        ).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=16) as response:
        priority, _, index = json.load(response)["content"].strip().partition(" ")
    if priority not in priorities or index not in {str(i) for i in range(len(choices))}:
        raise ValueError("Incomplete model response")
    return priority, choices[int(index)]


def options(query, role, grants, previous, suggestion):
    """Limit the answer space before generation. No grants from user text."""
    q = query.lower().replace("ё", "е")

    def match(pattern):
        return re.search(pattern, q)

    def transfer(topic):
        return (
            topic,
            "admin",
            [],
            [ACK.get(topic, TRANSFER), TRANSFER]
            if topic in {"access", "incident"}
            else [ACK.get(topic, TRANSFER)],
        )

    if match(
        r"аккаунт|парол|логин|восстанов|почт[уыае]|не могу войти|вход[а ]|войти в|учетн"
    ):
        return transfer("account")
    if suggestion or match(
        r"предлага|предложени|добавьте|хотелось бы|было бы (здорово|хорошо|удобно)|идея для|улучшени"
    ):
        return transfer("feedback")
    if match(
        r"оператор|администратор|человек|не помог|не решен|не сработал|специалист|живой поддерж"
    ):
        return transfer("other")
    if (
        not match(r"ошиб|сбой|не работает|у всех|вся группа")
        and match(r"следующ\w* курс")
        and "previous_locked" in grants
        and match(r"порядок|не открыва|недоступ|заблокирован")
    ):
        doc = GUIDE_BY_ID["order"]
        if allowed(doc, role, grants):
            return "access", "answer", ["order"], [doc["text"], SHORT["order"]]
    if match(
        r"ошиб|сбой|не работает|не открыва|не груз|не загру|завис|вылета|не отправ|не могу (открыть|отправить|загрузить)|недоступ|белый экран|упал|сломал|не может откры"
    ):
        return transfer("incident")
    if match(
        r"изменить прав|дайте доступ|измените|чуж|другого студент|снять огранич|повысьте|оспор"
    ):
        return transfer("access")

    # A match alone does not establish that the instruction applies.
    requested = []
    if match(r"пул[аеуы]?\b|банк[ае]? вопрос"):
        requested = ["pool"]
    elif match(r"черновик|публикаци|опубликов|мои правки|новую редакцию"):
        requested = ["draft"]
    elif match(r"провер\w* (работ|практик)|практик\w* групп"):
        requested = ["group"]
    elif match(
        r"(отправил|сдал|проверя|оценк).*(практик|работ)|(практик|работ).*(оценк|отправил|сдал)"
    ):
        requested = ["practice"]
    elif match(r"доступ|заблокирован|открыть курс"):
        return transfer("access")
    elif match(
        r"о вас|о (вашей )?(компании|платформе)|окели|кто вы|чему (здесь )?учат"
    ):
        requested = ["about"]
    else:
        if match(r"\bтф\b|трудов\w* функц"):
            requested.append("functions")
        if match(r"\bтд\b|трудов\w* действи"):
            requested.append("actions")
        if not requested and match(r"траектори|что такое курс|что значит курс"):
            requested = ["trajectory"]
    if (
        not requested
        and previous
        and match(r"кратк|короче|подробн|еще раз|поясн|пример|проще|связаны")
    ):
        requested = previous
    if not requested:
        return (
            "other",
            "clarify",
            [],
            [
                CLARIFY,
                "Уточните, пожалуйста, с чем нужна помощь. Что вы видите на экране?",
            ],
        )
    articles = [GUIDE_BY_ID[k] for k in requested]
    if not all(allowed(a, role, grants) for a in articles):
        return transfer("access")
    # Expand terms with the matching headings before ranking the permitted corpus.
    expanded = query + " " + " ".join(a["title"] for a in articles)
    hits = retrieve(GUIDE_BY_ID.values(), expanded, role, grants)
    if not all(a in hits for a in articles):
        return transfer("other")
    full = " ".join(a["text"] for a in articles)
    short = " ".join(SHORT.get(a["id"], a["text"]) for a in articles)
    choices = [full, short]
    if match(r"кратк|короче|проще"):
        choices = [short]
    elif match(r"подробн"):
        choices = [full]
    return TOPICS[requested[0]], "answer", requested, choices


def respond(ticket, message, suggestion=False):
    history = ticket["messages"]
    previous = history[-1].get("sources", []) if history else []
    query = message
    if ticket["route"] == "clarify":
        query = history[-2]["text"] + "\n" + message
    category, route, sources, choices = options(
        query, ticket["role"], ticket["grants"], previous, suggestion
    )
    if route == "clarify" and any(m.get("clarification") for m in history):
        route, choices = "admin", [TRANSFER]
    urgent = re.search(
        r"вся группа|у всех|всей групп|массов|через \d+ мин|до .{0,30}\d+ мин|занятие уже",
        query.lower(),
    )
    priorities = ["normal"]
    if category == "incident":
        priorities = ["high"] if urgent else ["normal", "high"]
    priority, text, engine = priorities[0], choices[0], "guide"
    if USE_MODEL:
        try:
            priority, text = model_reply(history, message, choices, priorities)
            engine = "qwen"
        except (OSError, ValueError, KeyError, TypeError):
            text, route, sources, engine = TRANSFER, "admin", [], "fallback"
    return (
        category,
        route,
        priority,
        {
            "author": "assistant",
            "text": text,
            "engine": engine,
            "sources": sources,
            "clarification": route == "clarify",
        },
    )
