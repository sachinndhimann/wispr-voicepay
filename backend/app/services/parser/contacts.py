"""Resolve a spoken recipient phrase against saved contacts.

Rules (from the build spec): exact matches may resolve, but fuzzy matches are
only ever offered as candidates. Nothing here silently picks a contact the
user did not clearly name.

Match tiers:
  exact     full name or alias equals the phrase           -> resolved if unique
  name      every spoken word is a word of the name/alias  -> resolved if unique
            ("Rahul" -> "Rahul Sharma" when only one Rahul)
  concept   same payee type ("vegetable vendor" ~ alias "sabzi wala")
  fuzzy     RapidFuzz (or difflib) similarity               -> suggested only
"""
from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any, Iterable

from . import lexicon as lx
from .text import fold, tokenize

try:  # optional dependency, listed in requirements.txt
    from rapidfuzz import fuzz as _rf_fuzz
except ImportError:  # pragma: no cover - exercised only without rapidfuzz
    _rf_fuzz = None

FUZZY_THRESHOLD = 78


def _get(c: Any, name: str, default=None):
    return c.get(name, default) if isinstance(c, dict) else getattr(c, name, default)


def name_keys(phrase: str) -> list[str]:
    """Folded words of a name with honorifics dropped and 'wale/vala' -> 'wala'."""
    out = []
    for t in tokenize(phrase):
        if t.kind != "word" or t.key in lx.HONORIFICS:
            continue
        out.append("wala" if t.key in lx.WALA else t.key)
    # "sabziwala" == "sabzi wala"
    joined = []
    for k in out:
        if k.endswith("wala") and len(k) > 4 and k not in ("wala",):
            joined.extend([k[:-4], "wala"])
        elif k.endswith(("wale", "vala", "vale")) and len(k) > 4:
            joined.extend([k[:-4], "wala"])
        else:
            joined.append(k)
    return joined


@dataclass
class Candidate:
    contact_id: int
    name: str
    upi_id: str | None
    category: str | None
    score: float
    reason: str  # exact | name | concept | fuzzy

    def as_dict(self) -> dict:
        return {"contact_id": self.contact_id, "name": self.name, "upi_id": self.upi_id,
                "category": self.category, "score": round(self.score, 1), "reason": self.reason}


@dataclass
class MatchResult:
    status: str  # resolved | ambiguous | suggested | none
    contact: Candidate | None = None
    candidates: list[Candidate] = field(default_factory=list)


def _forms(contact) -> list[list[str]]:
    forms = [name_keys(_get(contact, "name", ""))]
    forms += [name_keys(a) for a in (_get(contact, "aliases") or [])]
    return [f for f in forms if f]


def _concepts(keys: list[str]) -> set[str]:
    return {c.key for k in keys if (c := lx.concept_for([k]))}


def _cand(contact, score: float, reason: str) -> Candidate:
    return Candidate(int(_get(contact, "id")), _get(contact, "name"), _get(contact, "upi_id"),
                     _get(contact, "category"), score, reason)


def _similarity(a: str, b: str) -> float:
    if _rf_fuzz is not None:
        return float(max(_rf_fuzz.ratio(a, b), _rf_fuzz.token_set_ratio(a, b) - 5))
    return SequenceMatcher(None, a, b).ratio() * 100


def match_contact(phrase: str | None, contacts: Iterable[Any], limit: int = 4) -> MatchResult:
    contacts = list(contacts)
    if not phrase or not contacts:
        return MatchResult("none")
    keys = name_keys(phrase)
    if not keys:
        return MatchResult("none")
    joined = " ".join(keys)

    exact, by_name, by_concept = [], [], []
    phrase_concepts = _concepts(keys)
    meaningful = [k for k in keys if k != "wala"]
    for c in contacts:
        forms = _forms(c)
        if any(" ".join(f) == joined for f in forms):
            exact.append(_cand(c, 100, "exact"))
            continue
        if meaningful and any(all(k in f for k in meaningful) for f in forms):
            by_name.append(_cand(c, 95, "name"))
            continue
        contact_concepts = set().union(*(_concepts(f) for f in forms)) if forms else set()
        if phrase_concepts and phrase_concepts & contact_concepts:
            by_concept.append(_cand(c, 90, "concept"))

    for tier in (exact, by_name, by_concept):
        if len(tier) == 1:
            return MatchResult("resolved", tier[0], tier)
        if len(tier) > 1:
            return MatchResult("ambiguous", None, tier[:limit])

    scored = []
    for c in contacts:
        best = max((_similarity(joined, " ".join(f)) for f in _forms(c)), default=0)
        # also compare against the first word, so "Rahool" ~ "Rahul Sharma"
        best = max([best] + [_similarity(joined, f[0]) for f in _forms(c)])
        if best >= FUZZY_THRESHOLD:
            scored.append(_cand(c, best, "fuzzy"))
    scored.sort(key=lambda x: -x.score)
    if scored:
        return MatchResult("suggested", None, scored[:limit])
    return MatchResult("none")
