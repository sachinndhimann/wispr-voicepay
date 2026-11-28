"""Relative and absolute due-date extraction from a token list."""
from __future__ import annotations

import calendar
from datetime import date, timedelta

from . import lexicon as lx
from .text import Token


def _month_end(d: date) -> date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def _next_day_of_month(today: date, day: int) -> date | None:
    for add in range(0, 3):
        y, m = today.year + (today.month - 1 + add) // 12, (today.month - 1 + add) % 12 + 1
        if day <= calendar.monthrange(y, m)[1]:
            d = date(y, m, day)
            if d >= today:
                return d
    return None


def _date_for_month(today: date, day: int, month: int) -> date | None:
    for y in (today.year, today.year + 1):
        try:
            d = date(y, month, day)
        except ValueError:
            return None
        if d >= today:
            return d
    return None


def extract_date(tokens: list[Token], today: date) -> date | None:
    """Find a due date in tokens, marking consumed tokens with role 'date'.

    Numbers that look like dates/times/counts are tagged so they are never
    read as amounts."""
    found: date | None = None

    def take(*toks: Token) -> None:
        for t in toks:
            t.role = t.role or "date"

    n = len(tokens)
    for i, t in enumerate(tokens):
        nxt = tokens[i + 1] if i + 1 < n else None
        prv = tokens[i - 1] if i > 0 else None
        # numeric roles first: never an amount
        if t.kind == "num" and not t.role:
            if nxt is not None and nxt.key in lx.DATE_SUFFIX:
                d = _next_day_of_month(today, int(t.value)) if 1 <= t.value <= 31 else None
                take(t, nxt)
                found = found or d
                continue
            if nxt is not None and nxt.key in lx.MONTHS and 1 <= t.value <= 31:
                take(t, nxt)
                found = found or _date_for_month(today, int(t.value), lx.MONTHS[nxt.key])
                continue
            if prv is not None and prv.key in lx.MONTHS and 1 <= t.value <= 31 and prv.role == "":
                take(prv, t)
                found = found or _date_for_month(today, int(t.value), lx.MONTHS[prv.key])
                continue
            if nxt is not None and nxt.key in lx.TIME_SUFFIX:
                t.role = "time"
                continue
            if nxt is not None and nxt.key in lx.COUNT_SUFFIX and t.value <= 31:
                t.role = "count"
                continue
        if t.kind == "num" and t.role == "ordinal":
            if nxt is not None and nxt.key in lx.MONTHS:
                take(t, nxt)
                found = found or _date_for_month(today, int(t.value), lx.MONTHS[nxt.key])
            else:
                found = found or (_next_day_of_month(today, int(t.value)) if 1 <= t.value <= 31 else None)
            continue
        if t.kind != "word" or t.role:
            continue
        if t.key in lx.DAY_OFFSET_WORDS:
            take(t)
            found = found or today + timedelta(days=lx.DAY_OFFSET_WORDS[t.key])
        elif t.key in lx.NEXT_WORDS and nxt is not None and nxt.key in lx.WEEK_WORDS:
            take(t, nxt)
            found = found or today + timedelta(days=7)
        elif t.key in lx.NEXT_WORDS and nxt is not None and nxt.key in lx.MONTH_WORDS:
            take(t, nxt)
            first_next = _month_end(today) + timedelta(days=1)
            found = found or first_next
        elif t.key in lx.MONTH_WORDS and nxt is not None and nxt.key in lx.END_WORDS:
            take(t, nxt)
            found = found or _month_end(today)
        elif (t.key in lx.MONTH_WORDS and nxt is not None and nxt.key in lx.POSSESSIVE
              and i + 2 < n and tokens[i + 2].key in lx.END_WORDS):  # "mahine ke end"
            take(t, nxt, tokens[i + 2])
            found = found or _month_end(today)
        elif t.key in lx.END_WORDS and nxt is not None and (
                nxt.key in lx.MONTH_WORDS or (nxt.key == "of" and i + 2 < n and tokens[i + 2].key in lx.MONTH_WORDS)):
            take(t, nxt)
            if nxt.key == "of":
                take(tokens[i + 2])
            found = found or _month_end(today)
        elif t.key in lx.WEEKDAYS:
            take(t)
            ahead = (lx.WEEKDAYS[t.key] - today.weekday()) % 7 or 7
            found = found or today + timedelta(days=ahead)
    return found
