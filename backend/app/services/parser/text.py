"""Text normalisation, tokenisation and number reading for VoicePay utterances.

Handles Latin (English, romanised Hindi/Punjabi), Devanagari and Gurmukhi
scripts, including mixed-script input. Everything here is deterministic and
dependency free.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# --------------------------------------------------------------------------
# Folding: one canonical key per word, used for every dictionary lookup.
# --------------------------------------------------------------------------

# Nukta, adhak, tippi, bindi, anusvara, chandrabindu, visarga: STT engines
# are inconsistent about these, so lookups ignore them.
_STRIP_MARKS = {
    "़", "਼",  # nukta
    "ੱ",            # adhak
    "ੰ", "ਂ",  # tippi, bindi
    "ँ", "ं",  # chandrabindu, anusvara
}
_DIGITS = str.maketrans("०१२३४५६७८९੦੧੨੩੪੫੬੭੮੯", "01234567890123456789")


def fold(word: str) -> str:
    """Canonical lookup key: lowercase, script digits to ASCII, marks removed."""
    w = unicodedata.normalize("NFD", word.lower().translate(_DIGITS))
    w = "".join(ch for ch in w if ch not in _STRIP_MARKS)
    return unicodedata.normalize("NFC", w)


def fold_set(words) -> frozenset[str]:
    return frozenset(fold(w) for w in words)


def script_of(text: str) -> str:
    """Dominant script: 'deva', 'guru' or 'latn'."""
    deva = sum(1 for ch in text if "ऀ" <= ch <= "ॿ")
    guru = sum(1 for ch in text if "਀" <= ch <= "੿")
    latn = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    best = max(deva, guru, latn)
    if best == 0 or best == latn:
        return "latn"
    return "deva" if deva >= guru else "guru"


# --------------------------------------------------------------------------
# Tokens
# --------------------------------------------------------------------------

@dataclass
class Token:
    raw: str            # surface form as spoken/typed
    key: str            # folded lookup key
    kind: str           # word | num | cur | sep | unclear
    value: float | None = None
    # set by later passes
    role: str = ""      # amount | date | time | count | phone | ordinal | ""
    tags: set[str] = field(default_factory=set)

    def __repr__(self) -> str:  # compact for test failure output
        v = f"={self.value:g}" if self.value is not None else ""
        r = f"/{self.role}" if self.role else ""
        return f"{self.kind}:{self.raw}{v}{r}"


CURRENCY_WORDS = fold_set([
    "rs", "rs.", "inr", "rupees", "rupee", "rupaye", "rupaiye", "rupay", "rupaiya",
    "rupiya", "rupiye", "rupya", "rupye", "ruppe", "rupe", "rupai", "rupaya", "rupaee",
    "rupayi", "rupaiyan", "bucks", "रुपये", "रुपए", "रूपये", "रूपए", "रुपया", "रुपय",
    "रु", "ਰੁਪਏ", "ਰੁਪਈਏ", "ਰੁਪਿਆ", "ਰੁਪਏ", "₹",
])

SEPARATORS = {",", ";", ".", "।", "|", "!", "?", "&"}

UNCLEAR_MARKERS = fold_set([
    "inaudible", "unintelligible", "unclear", "noise", "mumble", "crosstalk",
])

_TOKEN_RE = re.compile(
    r"\[[^\]]*\]"                                   # [inaudible] style STT tags
    r"|₹"
    r"|\d+(?:\.\d+)?(?:k|st|nd|rd|th)?(?![a-z])"   # 500, 1.5k, 5th
    r"|[a-zऀ-ॣ०-ॿ਀-੿']+"
    r"|[,;.।|!?&]",
)


def _pre_normalise(text: str) -> str:
    t = unicodedata.normalize("NFC", text).translate(_DIGITS).lower()
    t = t.replace("’", "'").replace("‘", "'")
    t = re.sub(r"(?<=\d),(?=\d{2,3}\b)", "", t)          # 1,500 / 1,50,000
    t = re.sub(r"(?<=\d)\s*/-", " ", t)                   # 500/-
    t = re.sub(r"\b(rs|inr)\.\s*", r"\1 ", t)               # rs. 500
    t = re.sub(r"\b(rs|inr)(?=\d)", r"\1 ", t)              # rs500
    t = re.sub(r"(?<=\d)(rs|rupees?|rupaye)\b", r" \1", t)  # 500rs
    t = re.sub(r"₹\s*", " ₹ ", t)
    t = re.sub(r"\.{2,}|…", " ... ", t)
    return t


def tokenize(text: str) -> list[Token]:
    out: list[Token] = []
    norm = _pre_normalise(text)
    for m in _TOKEN_RE.finditer(norm):
        raw = m.group(0)
        key = fold(raw)
        if raw.startswith("["):
            out.append(Token(raw, key, "unclear"))
        elif raw in SEPARATORS:
            out.append(Token(raw, key, "sep"))
        elif key in CURRENCY_WORDS:
            out.append(Token(raw, key, "cur"))
        elif raw[0].isdigit():
            out.append(_digit_token(raw))
        elif key in UNCLEAR_MARKERS:
            out.append(Token(raw, key, "unclear"))
        else:
            out.append(Token(raw, key, "word"))
    # "..." produced by _pre_normalise is three "." separators: mark as a
    # possible clipped-audio hint but keep it a separator.
    return out


def _digit_token(raw: str) -> Token:
    if raw.endswith(("st", "nd", "rd", "th")):
        tok = Token(raw, raw, "num", float(raw[:-2]))
        tok.role = "ordinal"
        return tok
    if raw.endswith("k"):
        return Token(raw, raw, "num", float(raw[:-1]) * 1000)
    tok = Token(raw, raw, "num", float(raw))
    if len(raw.split(".")[0]) >= 10:
        tok.role = "phone"
    return tok


# --------------------------------------------------------------------------
# Number words: "do sau pachas", "dedh hazaar", "saade teen sau",
# "two thousand five hundred", "ਪੰਜ ਸੌ", "पाँच सौ".
# --------------------------------------------------------------------------

def _table(pairs: dict[int | float, list[str]]) -> dict[str, float]:
    return {fold(w): float(v) for v, words in pairs.items() for w in words}


UNIT_WORDS = _table({
    1: ["ek", "ik", "ikk", "one", "एक", "ਇੱਕ", "ਇਕ"],
    2: ["do", "two", "दो", "ਦੋ"],
    3: ["teen", "tin", "tinn", "three", "तीन", "ਤਿੰਨ"],
    4: ["char", "chaar", "chār", "four", "चार", "ਚਾਰ"],
    5: ["paanch", "panch", "paach", "panj", "five", "पांच", "पाँच", "ਪੰਜ"],
    6: ["chhe", "chhah", "chhah", "chhai", "che", "six", "छह", "छः", "छे", "ਛੇ"],
    7: ["saat", "sat", "satt", "seven", "सात", "ਸੱਤ"],
    8: ["aath", "ath", "atth", "eight", "आठ", "ਅੱਠ"],
    9: ["nau", "nine", "नौ", "ਨੌਂ", "ਨੌ"],
    10: ["das", "dus", "ten", "दस", "ਦਸ"],
    11: ["gyarah", "gyara", "eleven", "ग्यारह", "ਗਿਆਰਾਂ"],
    12: ["barah", "baarah", "bara", "twelve", "बारह", "ਬਾਰਾਂ"],
    13: ["thirteen", "terah"], 14: ["fourteen", "chaudah"],
    15: ["fifteen", "pandrah", "pandra", "पंद्रह", "ਪੰਦਰਾਂ"],
    16: ["sixteen", "solah"], 17: ["seventeen", "satrah"], 18: ["eighteen", "atharah"],
    19: ["nineteen", "unnis"],
    20: ["twenty", "bees", "bis", "वीस", "बीस", "ਵੀਹ", "veeh"],
    25: ["pachees", "pachchis", "pachis", "पच्चीस", "ਪੱਚੀ", "pachi"],
    30: ["thirty", "tees", "तीस", "ਤੀਹ", "teeh"],
    40: ["forty", "chalis", "chaalis", "चालीस", "ਚਾਲੀ", "chaali"],
    50: ["fifty", "pachas", "pachaas", "pachaas", "पचास", "ਪੰਜਾਹ", "panjah"],
    60: ["sixty"],  # "saath" also means "with"; deliberately left out
    70: ["seventy", "sattar", "सत्तर", "ਸੱਤਰ"],
    75: ["pachattar", "pachhattar"],
    80: ["eighty", "assi", "अस्सी", "ਅੱਸੀ"],
    90: ["ninety", "nabbe", "नब्बे", "ਨੱਬੇ"],
})
_TENS = {fold(w) for w in ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]}

MULTIPLIERS = _table({
    100: ["sau", "so", "hundred", "सौ", "ਸੌ"],
    1000: ["hazaar", "hazar", "hajar", "hajaar", "hazzar", "thousand", "हज़ार", "हजार", "ਹਜ਼ਾਰ", "ਹਜਾਰ"],
    100000: ["lakh", "lac", "lakhs", "लाख", "ਲੱਖ"],
})
SPECIAL_WORDS = _table({1.5: ["dedh", "dhed", "dedh", "डेढ़", "ਡੇਢ"],
                        2.5: ["dhai", "dhaai", "adhai", "ढाई", "ਢਾਈ"]})
FRACTION_PREFIX = _table({0.5: ["saade", "sade", "sadhe", "saadhe", "साढ़े", "ਸਾਢੇ"],
                          0.25: ["sava", "sawa", "सवा", "ਸਵਾ"],
                          -0.25: ["paune", "pone", "पौने", "ਪੌਣੇ"]})
_AND = fold_set(["and"])  # "two hundred and fifty"


def _base_at(tokens: list[Token], i: int) -> tuple[float, int, bool] | None:
    """Read a plain base number (digit token or unit words) starting at i.

    Returns (value, next_index, is_digit)."""
    if i >= len(tokens):
        return None
    t = tokens[i]
    if t.kind == "num" and not t.role:
        return t.value, i + 1, True
    if t.kind == "word" and t.key in UNIT_WORDS:
        v = UNIT_WORDS[t.key]
        if t.key in _TENS and i + 1 < len(tokens):
            nxt = tokens[i + 1]
            if nxt.kind == "word" and UNIT_WORDS.get(nxt.key, 99) < 10:
                return v + UNIT_WORDS[nxt.key], i + 2, False
        return v, i + 1, False
    return None


def read_number(tokens: list[Token], i: int) -> tuple[float, int] | None:
    """Read a spoken/written number starting at tokens[i].

    Unit words alone ("do", "teen") only count when followed by a multiplier or
    a currency word, because they are also verbs and counts ("kar do",
    "teen payment")."""
    total = 0.0
    j = i
    last_mult = float("inf")
    read_any = False
    while j < len(tokens):
        t = tokens[j]
        group: float | None = None
        nj = j
        if t.kind == "word" and t.key in FRACTION_PREFIX:
            b = _base_at(tokens, j + 1)
            if b and b[1] < len(tokens) and tokens[b[1]].key in MULTIPLIERS:
                mult = MULTIPLIERS[tokens[b[1]].key]
                group, nj = (b[0] + FRACTION_PREFIX[t.key]) * mult, b[1] + 1
                if mult >= last_mult:
                    break
                last_mult = mult
        elif t.kind == "word" and t.key in SPECIAL_WORDS:
            if j + 1 < len(tokens) and tokens[j + 1].key in MULTIPLIERS:
                mult = MULTIPLIERS[tokens[j + 1].key]
                if mult >= last_mult:
                    break
                group, nj, last_mult = SPECIAL_WORDS[t.key] * mult, j + 2, mult
        elif t.kind == "word" and t.key in MULTIPLIERS and not read_any:
            if t.key == fold("so"):
                break  # bare English "so"
            group, nj, last_mult = MULTIPLIERS[t.key], j + 1, MULTIPLIERS[t.key]
        else:
            b = _base_at(tokens, j)
            if b is None:
                break
            value, after, is_digit = b
            if after < len(tokens) and tokens[after].kind == "word" and tokens[after].key in MULTIPLIERS:
                mult = MULTIPLIERS[tokens[after].key]
                if mult >= last_mult:
                    break
                group, nj, last_mult = value * mult, after + 1, mult
            else:
                followed_by_cur = after < len(tokens) and tokens[after].kind == "cur"
                if read_any and value < last_mult:
                    group, nj = value, after
                elif not read_any and (is_digit or followed_by_cur):
                    group, nj = value, after
                if group is not None:
                    total += group
                    j = nj
                    read_any = True
                break  # a plain number always ends the phrase
        if group is None:
            break
        total += group
        j = nj
        read_any = True
        # allow "two hundred and fifty"
        if j + 1 < len(tokens) and tokens[j].key in _AND and _base_at(tokens, j + 1):
            j += 1
    if not read_any:
        return None
    return total, j


def collapse_numbers(tokens: list[Token]) -> list[Token]:
    """Replace number phrases with single num tokens."""
    out: list[Token] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t.kind == "num" and t.role:  # ordinal / phone: keep as is
            out.append(t)
            i += 1
            continue
        got = read_number(tokens, i) if t.kind in ("num", "word") else None
        if got:
            value, j = got
            raw = " ".join(x.raw for x in tokens[i:j])
            out.append(Token(raw, raw, "num", round(value, 2)))
            i = j
        else:
            out.append(t)
            i += 1
    return out
