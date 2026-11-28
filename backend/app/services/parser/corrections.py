"""Spoken corrections to drafts already on screen.

"Actually, make the salon payment 900, not 800" / "salon wala 800 nahi 900"
/ "doodh wala hata do" / "Rahul wala kal kar do". Only the targeted task
changes; every other task is returned untouched."""
from __future__ import annotations

import copy
from datetime import date

from .contacts import name_keys
from . import lexicon as lx
from .core import finalize, label_for, questions_for, tokens_for
from .dates import extract_date
from .language import join_list, rupees, say
from .text import Token

_EN_NEG = lx.fold_set(["not", "no"])
_IN_NEG = lx.fold_set(["nahi", "nahin", "nhi", "नहीं", "ਨਹੀਂ", "ਨਹੀ"])
_INSTEAD = lx.fold_set(["instead", "bajaye", "jagah"])
_KAR = lx.fold_set(["kar", "karo", "kardo", "karde", "kariye", "karna", "set", "make", "ਕਰ", "कर"])


def _amount_idx(tokens: list[Token]) -> list[int]:
    return [i for i, t in enumerate(tokens) if t.kind == "num" and not t.role]


def _task_score(task: dict, keys: set[str], amounts: set[float]) -> int:
    score = 0
    concept = task.get("concept")
    text_concepts = {c.key for k in keys if (c := lx.concept_for([k]))}
    if concept and concept in text_concepts:
        score += 3
    for field in ("spoken_recipient", "recipient_name", "purpose"):
        words = {k for k in name_keys(task.get(field) or "") if k != "wala"}
        if words & keys:
            score += 2
            break
    if task.get("amount") in amounts:
        score += 1
    return score


def looks_like_correction(text: str, tasks: list[dict]) -> bool:
    if not tasks:
        return False
    tokens = tokens_for(text)
    keys = {t.key for t in tokens if t.kind == "word"}
    n_amounts = len(_amount_idx(tokens))
    amounts = {tokens[i].value for i in _amount_idx(tokens)}
    refers = any(_task_score(t, keys, set()) > 0 for t in tasks)
    refers_or_amount = refers or any(_task_score(t, keys, amounts) > 0 for t in tasks)
    if keys & lx.STRONG_CORRECTION:
        return True
    if keys & lx.REMOVE_WORDS and refers:
        return True
    if keys & (_EN_NEG | _IN_NEG) and n_amounts >= 1 and refers_or_amount:
        return True
    if keys & lx.FROM_WORDS and n_amounts == 2 and refers_or_amount:  # "800 se 900"
        return True
    if keys & _KAR and n_amounts in (1, 2) and refers:
        return True
    return False


def _old_new(tokens: list[Token]) -> tuple[float | None, float | None]:
    idx = _amount_idx(tokens)
    vals = [tokens[i].value for i in idx]
    if not idx:
        return None, None
    if len(idx) == 1:
        return None, vals[0]
    old = None
    for i in idx:
        prev = tokens[i - 1].key if i > 0 else ""
        prev2 = tokens[i - 2].key if i > 1 else ""
        nxt = tokens[i + 1].key if i + 1 < len(tokens) else ""
        if prev in _EN_NEG or prev in _INSTEAD or (prev == "of" and prev2 in _INSTEAD):
            old = tokens[i].value          # "not 800", "instead of 800"
        elif nxt in _IN_NEG or nxt in lx.FROM_WORDS:
            old = tokens[i].value          # "800 nahi", "800 se", "800 ton"
        elif prev == "from":
            old = tokens[i].value
        if old is not None:
            break
    if old is None:
        old = vals[0]
    new = next((v for v in reversed(vals) if v != old), None)
    return old, new


def apply_correction(text: str, tasks: list[dict], today: date | None, loc: str) -> dict:
    today = today or date.today()
    tasks = copy.deepcopy(tasks)
    tokens = tokens_for(text)
    due = extract_date(tokens, today)
    keys = {t.key for t in tokens if t.kind == "word"}
    old, new = _old_new(tokens)
    remove = bool(keys & lx.REMOVE_WORDS)

    scores = [(_task_score(t, keys, {old} if old is not None else set()), i) for i, t in enumerate(tasks)]
    best = max((s for s, _ in scores), default=0)
    top = [i for s, i in scores if s == best and s > 0]
    if not top and old is not None:
        top = [i for i, t in enumerate(tasks) if t.get("amount") == old]
    if not top and len(tasks) == 1:
        top = [0]

    result = {"tasks": tasks, "changed_task_ids": [], "removed_task_ids": [], "clarifications": []}
    if len(top) != 1:
        options = [label_for(tasks[i], loc) for i in (top or range(len(tasks)))]
        q = say("which_task", loc, options=join_list(options, loc, "or"))
        result["clarifications"].append({"draft_id": None, "kind": "which_task", "field": None,
                                         "options": [tasks[i]["draft_id"] for i in (top or range(len(tasks)))],
                                         "question": q})
        result["message"] = q
        return result

    t = tasks[top[0]]
    label = label_for(t, loc)
    if remove and new is None:
        tasks.pop(top[0])
        result["removed_task_ids"].append(t["draft_id"])
        result["message"] = say("removed", loc, label=label)
        return result
    if new is not None:
        t["amount"] = new
        t["issues"] = [i for i in t.get("issues", []) if i != "multiple_amounts"]
        finalize(t)
        result["changed_task_ids"].append(t["draft_id"])
        msg = say("updated_amount", loc, label=label, amt=rupees(new))
        extra = [q["question"] for q in questions_for(t, loc) if q["kind"] == "check_amount"]
        result["message"] = " ".join([msg] + extra)
        return result
    if due is not None:
        t["due_date"] = due.isoformat()
        finalize(t)
        result["changed_task_ids"].append(t["draft_id"])
        result["message"] = say("updated_date", loc, label=label, date=due.strftime("%d %b"))
        return result
    q = say("what_change", loc, label=label)
    result["clarifications"].append({"draft_id": t["draft_id"], "kind": "what_change", "field": None,
                                     "options": [], "question": q})
    result["message"] = q
    return result
