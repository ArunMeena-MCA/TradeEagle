"""Amount-in-words parser (English, incl. Indian lakh/crore), used to check words against figures."""
from __future__ import annotations

import re
from decimal import Decimal

_UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fourty": 40,
    "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_SCALES = {"thousand": 1_000, "lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "million": 1_000_000,
           "crore": 10_000_000, "crores": 10_000_000, "billion": 1_000_000_000}
_CENTS = re.compile(r"\b(cents?|paise|fils|pence)\b")


def _int_words(tokens: list[str]) -> int | None:
    total = current = 0
    seen = False
    for t in tokens:
        if t in _UNITS:
            current += _UNITS[t]
            seen = True
        elif t == "hundred":
            current = (current or 1) * 100
            seen = True
        elif t in _SCALES:
            total += (current or 1) * _SCALES[t]
            current = 0
            seen = True
        elif t == "and":
            continue
        else:
            continue  # currency names, "only", etc.
    return total + current if seen else None


def words_to_amount(text: str | None) -> Decimal | None:
    """'US Dollars Twenty-Eight Thousand Only' -> 28000; '... and Cents Fifty' -> 28000.50."""
    if not text:
        return None
    t = re.sub(r"[^a-z ]", " ", text.lower().replace("-", " "))
    parts = _CENTS.split(t, maxsplit=1)
    whole = _int_words(parts[0].split())
    if whole is None:
        return None
    cents = 0
    if len(parts) == 3:  # "<whole> and cents <n>" or "<whole> <n> cents"
        cents = _int_words(parts[2].split()) or 0
        if not cents:
            tail = parts[0].split(" and ")
            if len(tail) > 1:
                whole = _int_words(tail[0].split()) or whole
                cents = _int_words(tail[-1].split()) or 0
    return Decimal(whole) + Decimal(cents) / 100
