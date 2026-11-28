"""Turn one utterance into several draft payment tasks.

Pipeline: tokenise -> read numbers -> split into items on conjunctions and
pauses -> tag dates -> pick the amount, recipient and purpose of each item ->
merge fragments -> match recipients to contacts -> derive status and the
questions to ask. Rule based and deterministic, so an LLM extractor can later
be added in front of it and still be validated by the same finalize step.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Iterable

from .contacts import match_contact, name_keys
from . import lexicon as lx
from .dates import extract_date
from .language import count_word, detect_language, fragment, join_list, locale_for, rupees, say
from .text import Token, collapse_numbers, script_of, tokenize

UPI_SOFT_LIMIT = 100_000
LOW_CONFIDENCE = 0.6
SHARE_WORDS = lx.fold_set(["dono", "donon", "dono", "both", "each", "har", "sabko", "ਦੋਵਾਂ",
                           "dovan", "doven", "दोनों"])
_ARTICLES = lx.fold_set(["the", "a", "an", "my", "our", "mere", "mera", "meri", "apne", "apna"])


# --------------------------------------------------------------------------
# Chunk analysis
# --------------------------------------------------------------------------

@dataclass
class Chunk:
    tokens: list[Token]
    joined_by: str = ""  # "sep" | "conj" | ""
    amount: float | None = None
    extra_amounts: list[float] = field(default_factory=list)
    recipient: list[Token] = field(default_factory=list)
    purpose: list[Token] = field(default_factory=list)
    due: date | None = None
    leftover: list[Token] = field(default_factory=list)
    unclear: bool = False
    share: bool = False
    payee_from_purpose: bool = False

    @property
    def raw(self) -> str:
        return " ".join(t.raw for t in self.tokens if t.kind != "sep").strip()


def _is_content(t: Token) -> bool:
    return t.kind == "word" and not t.role and t.key not in lx.FILLERS and t.key not in SHARE_WORDS


def _is_name_part(t: Token) -> bool:
    return _is_content(t) or (t.kind == "word" and not t.role and t.key in lx.HONORIFICS)


def _run_back(tokens: list[Token], end: int, used: set[int], limit: int = 4) -> list[int]:
    idx = []
    i = end
    # allow one possessive between name and marker? no: "Rahul ko" is direct.
    while i >= 0 and len(idx) < limit and i not in used and _is_name_part(tokens[i]):
        idx.insert(0, i)
        i -= 1
    while idx and tokens[idx[0]].key in lx.HONORIFICS and not _is_content(tokens[idx[0]]):
        idx.pop(0)
    return idx


def _run_fwd(tokens: list[Token], start: int, used: set[int], limit: int = 4) -> list[int]:
    i = start
    while i < len(tokens) and tokens[i].kind == "word" and tokens[i].key in _ARTICLES:
        i += 1
    idx = []
    while i < len(tokens) and len(idx) < limit and i not in used and _is_name_part(tokens[i]):
        idx.append(i)
        i += 1
    return idx


def analyse(chunk: Chunk, today: date) -> Chunk:
    toks = chunk.tokens
    for t in toks:
        if t.role in ("date", "amount", "time", "count"):
            t.role = ""  # re-analysis after a merge
    chunk.due = extract_date(toks, today)
    chunk.unclear = any(t.kind == "unclear" for t in toks)
    chunk.share = any(t.key in SHARE_WORDS for t in toks)

    # amounts: prefer a number next to a currency word
    nums = [i for i, t in enumerate(toks) if t.kind == "num" and not t.role]
    cur_adj = [i for i in nums if (i + 1 < len(toks) and toks[i + 1].kind == "cur")
               or (i > 0 and toks[i - 1].kind == "cur")]
    chosen = (cur_adj or nums or [None])[0]
    chunk.amount = toks[chosen].value if chosen is not None else None
    chunk.extra_amounts = [toks[i].value for i in nums if i != chosen]
    if chosen is not None:
        toks[chosen].role = "amount"

    used: set[int] = set()
    purpose: list[int] = []
    recipient: list[int] = []

    # purpose: "for rent" / "rent ke liye" / "kiraye layi"
    for i, t in enumerate(toks):
        if t.kind != "word" or purpose:
            continue
        if t.key in lx.PURPOSE_AFTER:
            purpose = _run_fwd(toks, i + 1, used)
        elif t.key in lx.PURPOSE_BEFORE:
            j = i - 1
            while j >= 0 and toks[j].key in lx.POSSESSIVE:
                j -= 1
            purpose = _run_back(toks, j, used)
    used.update(purpose)

    # recipient: postposition marker ("Rahul ko", "Gurpreet nu")
    for i, t in enumerate(toks):
        if t.kind == "word" and t.key in lx.RECIPIENT_MARKERS:
            recipient = _run_back(toks, i - 1, used)
            if recipient:
                break
    # English: "pay Rahul", "send 500 to Rahul"
    if not recipient:
        for i, t in enumerate(toks):
            if t.kind == "word" and t.key in lx.EN_RECIPIENT_LEAD:
                recipient = _run_fwd(toks, i + 1, used)
                if recipient:
                    break
    # "bijli ka bill", "school ki fees": payee and purpose in one
    bill_payee: list[int] = []
    for i, t in enumerate(toks):
        if t.kind == "word" and t.key in lx.BILL_WORDS and i >= 2 and toks[i - 1].key in lx.POSSESSIVE:
            bill_payee = _run_back(toks, i - 2, used | set(recipient))
            if bill_payee:
                break
    if bill_payee:
        if not purpose:
            purpose = bill_payee
        if not recipient:
            recipient = bill_payee
    used.update(recipient)
    used.update(purpose)

    # fallback: the content run closest to the amount
    if not recipient:
        runs, cur = [], []
        for i, t in enumerate(toks):
            if i not in used and _is_name_part(t):
                cur.append(i)
            else:
                if cur:
                    runs.append(cur)
                cur = []
        if cur:
            runs.append(cur)
        runs = [r for r in runs if any(_is_content(toks[i]) for i in r)]
        if runs:
            anchor = chosen if chosen is not None else 0
            runs.sort(key=lambda r: min(abs(i - anchor) for i in r))
            recipient = runs[0][:4]
            used.update(recipient)

    # a lone purpose concept is also the payee ("salon 800" / "800 for milk")
    chunk.payee_from_purpose = False
    if not recipient and purpose and lx.concept_for([toks[i].key for i in purpose]):
        recipient = purpose
        chunk.payee_from_purpose = not bill_payee

    chunk.recipient = [toks[i] for i in recipient]
    chunk.purpose = [toks[i] for i in purpose]
    chunk.leftover = [t for i, t in enumerate(toks) if i not in used and _is_content(t)]
    return chunk


def split_chunks(tokens: list[Token]) -> list[Chunk]:
    chunks: list[Chunk] = []
    cur: list[Token] = []
    joined = ""
    for t in tokens:
        if t.kind == "sep" or (t.kind == "word" and t.key in lx.CONJUNCTIONS):
            if cur:
                chunks.append(Chunk(cur, joined))
                cur = []
            joined = "sep" if t.kind == "sep" else "conj"
            continue
        cur.append(t)
    if cur:
        chunks.append(Chunk(cur, joined))
    return chunks


def _has_recipient(c: Chunk) -> bool:
    return bool(c.recipient)


def merge_chunks(chunks: list[Chunk], today: date) -> list[Chunk]:
    for c in chunks:
        analyse(c, today)
    changed = True
    while changed and len(chunks) > 1:
        changed = False
        for i, c in enumerate(chunks):
            empty = c.amount is None and not c.recipient and not c.unclear and not c.leftover
            if empty:  # "dene hain", "aaj", "₹"
                target = i - 1 if i > 0 else i + 1
                a, b = sorted((i, target))
                chunks[a] = analyse(Chunk(chunks[a].tokens + chunks[b].tokens, chunks[a].joined_by), today)
                del chunks[b]
                changed = True
                break
            if i > 0 and c.payee_from_purpose and c.amount is None and chunks[i - 1].amount is not None:
                # "Gurpreet nu 2000, kiraye layi": trailing purpose belongs to the previous item
                p = chunks[i - 1]
                chunks[i - 1] = analyse(Chunk(p.tokens + c.tokens, p.joined_by), today)
                del chunks[i]
                changed = True
                break
            if i + 1 < len(chunks):
                n = chunks[i + 1]
                rec_then_amt = c.recipient and c.amount is None and n.amount is not None and not n.recipient
                amt_then_rec = (c.amount is not None and not c.recipient and n.recipient
                                and n.amount is None and n.joined_by == "sep")
                if rec_then_amt or amt_then_rec:
                    chunks[i] = analyse(Chunk(c.tokens + n.tokens, c.joined_by), today)
                    del chunks[i + 1]
                    changed = True
                    break
    # "Rahul aur Amit dono ko 500": share the amount backwards
    for i in range(len(chunks) - 1, 0, -1):
        if chunks[i].share and chunks[i].amount is not None:
            j = i - 1
            while j >= 0 and chunks[j].amount is None and chunks[j].recipient:
                chunks[j].amount = chunks[i].amount
                j -= 1
    return chunks


# --------------------------------------------------------------------------
# Draft tasks
# --------------------------------------------------------------------------

def _display(tokens: list[Token]) -> str:
    script = script_of(" ".join(t.raw for t in tokens))
    out = []
    for t in tokens:
        if t.key in lx.WALA:
            out.append({"deva": "वाला", "guru": "ਵਾਲਾ"}.get(script, "wala"))
        elif t.raw.isascii():
            out.append(t.raw.capitalize() if not out else t.raw)
        else:
            out.append(t.raw)
    s = " ".join(out)
    return s[:1].upper() + s[1:] if s.isascii() else s


def new_draft_id() -> str:
    return "d_" + uuid.uuid4().hex[:8]


def draft_from_chunk(c: Chunk, language: str, source: str) -> dict:
    rec_keys = [t.key for t in c.recipient]
    pur_keys = [t.key for t in c.purpose]
    concept = lx.concept_for(pur_keys) or lx.concept_for(rec_keys)
    if c.purpose and not lx.concept_for(pur_keys):
        purpose = _display(c.purpose)
    elif concept:
        purpose = concept.labels["en"].capitalize()
    else:
        purpose = None
    spoken = _display(c.recipient) if c.recipient else None
    issues = []
    if c.extra_amounts:
        issues.append("multiple_amounts")
    if c.unclear:
        issues.append("unclear_audio")
    return {
        "draft_id": new_draft_id(),
        "recipient_name": spoken,
        "spoken_recipient": spoken,
        "contact_id": None,
        "upi_id": None,
        "amount": c.amount,
        "purpose": purpose,
        "concept": concept.key if concept else None,
        "category": concept.category if concept else None,
        "due_date": c.due.isoformat() if c.due else None,
        "language": language,
        "source_text": source,
        "notes": None,
        "status": "DRAFT",
        "match": {"status": "none", "reason": None},
        "candidates": [],
        "issues": issues,
        "needs_review": bool(c.unclear),
    }


def resolve_recipient(task: dict, contacts: list) -> dict:
    """Attach a contact only on an exact/unique match; otherwise list candidates."""
    if task.get("contact_id") is not None or not task.get("spoken_recipient"):
        return task
    m = match_contact(task["spoken_recipient"], contacts)
    task["match"] = {"status": m.status, "reason": m.contact.reason if m.contact else None}
    task["candidates"] = [c.as_dict() for c in m.candidates] if m.status != "resolved" else []
    if m.status == "resolved":
        apply_contact(task, m.contact.as_dict())
    return task


def apply_contact(task: dict, cand: dict) -> dict:
    task["contact_id"] = cand["contact_id"]
    task["recipient_name"] = cand["name"]
    task["upi_id"] = cand.get("upi_id")
    if not task.get("category") and cand.get("category"):
        task["category"] = cand["category"]
    task["candidates"] = []
    task["match"] = {"status": "resolved", "reason": cand.get("reason", "picked")}
    return task


def finalize(task: dict) -> dict:
    """Derive status and issues. Same rules as the backend's status derivation."""
    issues = [i for i in task.get("issues", []) if i in ("multiple_amounts", "unclear_audio", "low_confidence")]
    amt = task.get("amount")
    if amt is not None:
        task["amount"] = round(float(amt), 2)
        if amt <= 0:
            issues.append("invalid_amount")
            task["amount"] = None
        elif amt > UPI_SOFT_LIMIT:
            issues.append("over_upi_limit")
    if task.get("amount") is None:
        issues.append("missing_amount")
    if not task.get("recipient_name"):
        issues.append("missing_recipient")
    elif task.get("contact_id") is None:
        status = task.get("match", {}).get("status")
        issues.append({"ambiguous": "ambiguous_recipient", "suggested": "unconfirmed_recipient"}.get(
            status, "unknown_recipient"))
    elif not task.get("upi_id"):
        issues.append("missing_upi")
    task["issues"] = issues
    task["category"] = task.get("category") or "other"
    if "missing_recipient" in issues and task.get("amount") is not None:
        task["status"] = "NEEDS_RECIPIENT"
    elif task.get("amount") is None:
        task["status"] = "NEEDS_DETAILS"
    elif task.get("contact_id") is None or not task.get("upi_id"):
        task["status"] = "NEEDS_RECIPIENT"
    else:
        task["status"] = "READY_TO_PAY"
    return task


def label_for(task: dict, loc: str) -> str:
    concept = lx.CONCEPT_BY_KEY.get(task.get("concept") or "")
    if concept:
        return concept.labels.get(loc, concept.labels["en"])
    if task.get("purpose"):
        return task["purpose"]
    return task.get("recipient_name") or "?"


def questions_for(task: dict, loc: str) -> list[dict]:
    out = []
    tid = task["draft_id"]
    issues = task["issues"]
    name = task.get("spoken_recipient") or task.get("recipient_name")
    opts = task.get("candidates", [])
    if "ambiguous_recipient" in issues:
        out.append({"draft_id": tid, "kind": "choose_contact", "field": "recipient", "options": opts,
                    "question": say("ambiguous", loc, n=count_word(len(opts), loc), name=name,
                                    options=join_list([o["name"] for o in opts], loc))})
    elif "unconfirmed_recipient" in issues:
        out.append({"draft_id": tid, "kind": "confirm_contact", "field": "recipient", "options": opts,
                    "question": say("suggest", loc, name=name,
                                    options=join_list([o["name"] for o in opts], loc, "or"))})
    elif "unknown_recipient" in issues:
        out.append({"draft_id": tid, "kind": "info", "field": "recipient", "options": [],
                    "question": say("not_found", loc, name=name)})
    if "missing_recipient" in issues:
        out.append({"draft_id": tid, "kind": "missing_recipient", "field": "recipient", "options": [],
                    "question": say("missing_recipient", loc, amt=rupees(task.get("amount")))})
    if "missing_amount" in issues and task.get("recipient_name"):
        out.append({"draft_id": tid, "kind": "missing_amount", "field": "amount", "options": [],
                    "question": say("missing_amount", loc, name=name)})
    if "over_upi_limit" in issues:
        out.append({"draft_id": tid, "kind": "check_amount", "field": "amount", "options": [],
                    "question": say("over_limit", loc, amt=rupees(task.get("amount")))})
    return out


def summary_item(task: dict, loc: str) -> str:
    label = label_for(task, loc)
    if task.get("amount") is None:
        return fragment("item_no_amount", loc, label=label)
    return fragment("item", loc, amt=rupees(task["amount"]), label=label)


# --------------------------------------------------------------------------
# Public entry point for new tasks
# --------------------------------------------------------------------------

def tokens_for(text: str) -> list[Token]:
    return collapse_numbers(tokenize(text))


def parse_new_tasks(text: str, contacts: Iterable[Any], today: date | None = None,
                    stt_confidence: float | None = None,
                    language_hint: str | None = None) -> dict:
    today = today or date.today()
    contacts = list(contacts)
    tokens = tokens_for(text)
    language, loc = detect_language(text, tokens)
    if language_hint in ("en", "hi", "pa", "hinglish"):
        language, loc = language_hint, locale_for(language_hint, text)

    chunks = merge_chunks(split_chunks(tokens), today)
    utterance_date = next((c.due for c in chunks if c.due), None)

    tasks, unparsed = [], []
    for c in chunks:
        if c.amount is None and not c.recipient:
            if c.unclear or c.leftover or c.raw:
                unparsed.append(c.raw or "…")
            continue
        if c.due is None:
            c.due = utterance_date
        t = draft_from_chunk(c, language, text.strip())
        if stt_confidence is not None and stt_confidence < LOW_CONFIDENCE:
            t["needs_review"] = True
            t["issues"].append("low_confidence")
        tasks.append(finalize(resolve_recipient(t, contacts)))

    questions = [q for t in tasks for q in questions_for(t, loc)]
    return {"language": language, "locale": loc, "tasks": tasks, "unparsed": unparsed,
            "clarifications": questions}


def compose_new_message(result: dict, kept: int) -> str:
    loc = result["locale"]
    tasks = result["tasks"]
    parts = []
    if tasks:
        items = join_list([summary_item(t, loc) for t in tasks], loc)
        key = "found_one" if len(tasks) == 1 else "found"
        parts.append(say(key, loc, n=count_word(len(tasks), loc), items=items))
    blocking = [q for q in result["clarifications"] if q["kind"] != "info"]
    parts += [q["question"] for q in blocking[:2]]
    if result["unparsed"]:
        frag = result["unparsed"][0]
        parts.append(say("unclear_part", loc, frag=frag) if tasks or kept else say("nothing", loc))
    elif not tasks:
        parts.append(say("nothing", loc))
    if not tasks and kept:
        parts.append(say("kept", loc, n=kept))
    if any("low_confidence" in t["issues"] for t in tasks):
        parts.append(say("low_confidence", loc))
    return " ".join(parts)


def text_names_candidate(text: str, task: dict) -> dict | None:
    """'Rahul Sharma' said while a Rahul is pending -> that candidate."""
    keys = set(k for k in name_keys(text) if k != "wala")
    if not keys or not task.get("candidates"):
        return None
    hits = []
    for c in task["candidates"]:
        ckeys = set(name_keys(c["name"]))
        distinctive = ckeys - set(name_keys(task.get("spoken_recipient") or ""))
        if distinctive and distinctive <= keys | ckeys and distinctive & keys:
            hits.append(c)
    return hits[0] if len(hits) == 1 else None
