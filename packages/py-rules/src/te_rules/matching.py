"""Comparison helpers shared by rules (names, places, amounts)."""
from __future__ import annotations

from decimal import Decimal
from difflib import SequenceMatcher

from te_domain.normalize import normalize_name, normalize_text


def same_party(a: str | None, b: str | None, threshold: float = 0.85) -> bool:
    """Party names match ignoring case, punctuation and legal-form suffixes (ISBP 821 A23 typo tolerance)."""
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return True  # nothing to compare -> no conflict (absence is handled by other rules)
    if na == nb or na in nb or nb in na:
        return True
    # Typo tolerance forgives misspelt words, not a different word: 'X COMMODITIES TRADING' is not 'X COMMODITIES DMCC'
    ta, tb = na.split(), nb.split()
    only_a, only_b = [t for t in ta if t not in tb], [t for t in tb if t not in ta]
    if only_a and only_b and all(max(SequenceMatcher(None, x, y).ratio() for y in only_b) < 0.6 for x in only_a):
        return False
    return SequenceMatcher(None, na, nb).ratio() >= threshold


def same_place(lc_place: str | None, doc_place: str | None) -> bool:
    """A document port matches if the LC port name is contained (countries / 'PORT' words are optional)."""
    if not lc_place or not doc_place:
        return True
    stop = {"PORT", "OF", "THE", "ANY", "INDIA", "UAE", "CHINA", "USA", "SEAPORT", "HARBOUR"}
    a = [t for t in normalize_text(lc_place).split() if t not in stop]
    b = set(normalize_text(doc_place).split())
    if not a:
        return True
    if lc_place.upper().startswith("ANY "):
        return True
    hit = sum(1 for t in a if t in b)
    return hit / len(a) >= 0.6


def pct_of(amount: Decimal, pct: Decimal) -> Decimal:
    return (amount * pct / Decimal(100)).quantize(Decimal("0.01"))
