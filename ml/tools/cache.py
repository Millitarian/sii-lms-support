"""Cache only approved wording choices for an explicit list of generic FAQs."""

import hashlib
from threading import Lock

from backend.assistant import GUIDE_BY_ID
from backend.search import allowed

FAQ = {
    "что такое тф?": "functions",
    "что такое тд?": "actions",
    "что такое траектория?": "trajectory",
    "что такое окели знания?": "about",
}
_entries = {}
_lock = Lock()


def key_for(item, provider, version):
    q = item["message"].casefold().strip()
    doc_id = FAQ.get(q)
    if not doc_id or item["history"] or item["facts"] or item["clarifications_used"]:
        return None
    d = GUIDE_BY_ID[doc_id]
    public = not d["requires"] and not d["roles"] and allowed(d, item["role"], [])
    if not public or item["evidence"] != [{k: d[k] for k in ("id", "version", "text")}]:
        return None
    return (
        doc_id,
        d["version"],
        hashlib.sha256(d["text"].encode()).hexdigest(),
        item["role"],
        provider,
        version,
    )


def recall(key):
    with _lock:
        return key is not None and key in _entries


def remember(key):
    if key is not None:
        with _lock:
            if len(_entries) >= 64:
                _entries.clear()
            _entries[key] = True


def clear():
    with _lock:
        _entries.clear()
