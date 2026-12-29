"""Demo LMS adapter: effective grants belong to a profile AND its assigned object."""

from backend.assistant import GUIDE_BY_ID
from backend.search import allowed

BINDINGS = {
    "anna": {"previous_locked": "course-18", "practice_received": "practice-9"},
    "ivan": {"assigned_group": "group-7"},
    "maria": {"edit_course": "course-18"},
}


def effective(profile, grants, target=None, revoked=()):
    bindings = BINDINGS.get(profile, {})
    return [
        g
        for g in grants
        if g in bindings
        and g not in revoked
        and (target is None or bindings[g] == target)
    ]


def visible_sources(keys, role, grants):
    return all(k in GUIDE_BY_ID and allowed(GUIDE_BY_ID[k], role, grants) for k in keys)


def limit_history(row):
    """Filter at read time too, including assistant text accompanying a revoked link."""
    for message in row["messages"]:
        if not visible_sources(message.get("sources", []), row["role"], row["grants"]):
            message.update(
                text="Доступ к этой инструкции изменился. Обратитесь к администратору.",
                sources=[],
            )
    return row
