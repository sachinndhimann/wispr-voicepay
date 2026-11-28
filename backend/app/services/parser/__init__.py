"""Rule-based multi-task parser for VoicePay.

    from app.services.parser import parse_utterance, select_contact
    result = parse_utterance("Aaj sabzi wale ko 350, salon ko 800 aur doodh wale ko 120 rupaye dene hain",
                             contacts)

The result always carries the full draft list (earlier drafts first), so a
failed or unclear utterance never loses what was already understood.
"""
from __future__ import annotations

import copy
from datetime import date
from typing import Any, Iterable

from .core import (apply_contact, compose_new_message, finalize, parse_new_tasks, questions_for,
                   text_names_candidate, tokens_for)
from .corrections import apply_correction, looks_like_correction
from . import lexicon as lx
from .language import detect_language, locale_for, rupees, say

_PAY_NOW = lx.fold_set(["pay", "let's", "lets", "chalo", "abhi", "now", "karo", "kardo", "bhejo",
                       "bhejdo", "ਕਰੋ", "करो", "भेजो"])

__all__ = ["parse_utterance", "select_contact", "refresh_task"]


def _locale(text: str, existing: list[dict], hint: str | None) -> tuple[str, str]:
    if hint in ("en", "hi", "pa", "hinglish"):
        return hint, locale_for(hint, text)
    if text.strip():
        toks = tokens_for(text)
        lang, loc = detect_language(text, toks)
        prev = next((t.get("language") for t in reversed(existing) if t.get("language")), None)
        en_cues = sum(t.key in lx.ENGLISH_CUES for t in toks)
        if lang == "en" and prev and prev != "en" and en_cues < 2:
            return prev, locale_for(prev, text)  # "Rahul Sharma" keeps the conversation language
        return lang, loc
    lang = next((t.get("language") for t in existing if t.get("language")), "en")
    return lang, locale_for(lang)


def parse_utterance(text: str, contacts: Iterable[Any], existing_tasks: list[dict] | None = None,
                    today: date | None = None, stt_confidence: float | None = None,
                    mode: str = "auto", language_hint: str | None = None) -> dict:
    """mode: 'auto' (detect corrections), 'new' (always add), 'correct'."""
    contacts = list(contacts)
    existing = copy.deepcopy(existing_tasks or [])
    language, loc = _locale(text, existing, language_hint)
    base = {"language": language, "locale": loc, "new_task_ids": [], "changed_task_ids": [],
            "removed_task_ids": [], "clarifications": [], "unparsed": []}

    if not text or not text.strip():
        msg = say("nothing", loc) + (" " + say("kept", loc, n=len(existing)) if existing else "")
        return {**base, "intent": "unclear", "tasks": existing, "message": msg}

    # Voice answer to "which Rahul?": "Rahul Sharma"
    pending = [t for t in existing if t.get("candidates") and t.get("contact_id") is None]
    if pending and mode != "new":
        for t in pending:
            pick = text_names_candidate(text, t)
            if pick and not any(tok.kind == "num" and not tok.role for tok in tokens_for(text)):
                apply_contact(t, pick)
                finalize(t)
                msg = say("picked", loc, name=t["recipient_name"], amt=rupees(t.get("amount")))
                return {**base, "intent": "select_contact", "tasks": existing,
                        "changed_task_ids": [t["draft_id"]], "message": msg,
                        "clarifications": [q for x in existing for q in questions_for(x, loc)
                                           if q["kind"] != "info"]}

    if mode == "correct" or (mode == "auto" and looks_like_correction(text, existing)):
        r = apply_correction(text, existing, today, loc)
        return {**base, **r, "intent": "correction"}

    r = parse_new_tasks(text, contacts, today=today, stt_confidence=stt_confidence,
                        language_hint=language_hint)
    message = compose_new_message(r, kept=len(existing))
    intent = "new_tasks" if r["tasks"] else "unclear"
    pay_target = None
    keys = {t.key for t in tokens_for(text) if t.kind == "word"}
    if (len(r["tasks"]) == 1 and r["tasks"][0]["amount"] is None and keys & _PAY_NOW
            and r["tasks"][0]["contact_id"] is not None):
        # "Let's pay the vegetable vendor": the app should open the saved task for
        # this contact (inbox lookup), not create a new empty one.
        intent = "pay_request"
        pay_target = {"contact_id": r["tasks"][0]["contact_id"],
                      "recipient_name": r["tasks"][0]["recipient_name"]}
    return {**base, "language": r["language"], "locale": r["locale"], "intent": intent,
            "tasks": existing + r["tasks"], "new_task_ids": [t["draft_id"] for t in r["tasks"]],
            "clarifications": r["clarifications"], "unparsed": r["unparsed"], "message": message,
            "pay_target": pay_target}


def select_contact(task: dict, contact_id: int, contacts: Iterable[Any], locale: str = "en") -> dict:
    """User tapped a candidate (or picked any contact) on a review card."""
    from .contacts import _get  # local import to avoid a cycle
    task = copy.deepcopy(task)
    contact = next((c for c in contacts if int(_get(c, "id")) == int(contact_id)), None)
    if contact is None:
        raise KeyError(f"contact {contact_id} not found")
    apply_contact(task, {"contact_id": int(_get(contact, "id")), "name": _get(contact, "name"),
                         "upi_id": _get(contact, "upi_id"), "category": _get(contact, "category"),
                         "reason": "picked"})
    finalize(task)
    return {"task": task, "message": say("picked", locale, name=task["recipient_name"],
                                         amt=rupees(task.get("amount")))}


def refresh_task(task: dict, contacts: Iterable[Any], locale: str = "en") -> dict:
    """Re-validate a card after a manual edit (amount typed, name changed)."""
    from .core import resolve_recipient
    task = copy.deepcopy(task)
    if task.get("recipient_name") != task.get("spoken_recipient") and task.get("contact_id") is None:
        task["spoken_recipient"] = task.get("recipient_name")
        task["candidates"] = []
        resolve_recipient(task, list(contacts))
    finalize(task)
    return {"task": task, "clarifications": questions_for(task, locale)}
