"""Reversible PII redaction applied to every prompt before it leaves our boundary.

Levels (per tenant):
- ``none``   : nothing redacted (e.g. bank-approved private model endpoint).
- ``pii``    : personal identifiers: e-mail, phone, IBAN / bank account numbers, card numbers, Indian PAN,
               Aadhaar, passport numbers. Company names, ports and goods are NOT redacted - checking them is the job.
- ``strict`` : ``pii`` + person names with honorifics and street-address lines with postcodes.

Each distinct value maps to a stable token (``[EMAIL_1]``) so the model can still reason about equality; tokens
in the model output are mapped back by ``restore``. Presidio can be plugged in for NER-based detection.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

_PATTERNS: dict[str, list[tuple[str, re.Pattern[str]]]] = {
    "pii": [
        ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
        ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b")),
        ("CARD", re.compile(r"\b(?:\d[ -]?){13,19}\b(?=\D|$)")),
        ("AADHAAR", re.compile(r"\b\d{4}\s\d{4}\s\d{4}\b")),
        ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
        ("ACCOUNT", re.compile(r"(?i)\b(?:A/?C|ACCOUNT|ACCT)\.?\s*(?:NO\.?|NUMBER|#)?\s*:?\s*(\d[\d -]{6,20}\d)")),
        ("PHONE", re.compile(r"(?<![\w/])(?:\+\d{1,3}[\s-]?)?(?:\(?\d{2,5}\)?[\s-]?){2,4}\d{3,5}(?![\w/])")),
        ("PASSPORT", re.compile(r"(?i)\bPASSPORT\s*(?:NO\.?|NUMBER)?\s*:?\s*([A-Z]\d{7})\b")),
    ],
    "strict": [
        ("PERSON", re.compile(r"\b(?:MR|MRS|MS|MISS|DR|SHRI|SMT)\.?\s+[A-Z][A-Za-z.]+(?:\s+[A-Z][A-Za-z.]+){0,3}")),
        ("ADDRESS", re.compile(r"(?im)^.*\b\d{6}\b.*$")),  # Indian PIN code lines
    ],
}


@dataclass
class RedactionResult:
    text: str
    mapping: dict[str, str] = field(default_factory=dict)  # token -> original

    @property
    def summary(self) -> dict[str, int]:
        return dict(Counter(tok.strip("[]").rsplit("_", 1)[0] for tok in self.mapping))


class Redactor:
    def __init__(self, level: str = "pii") -> None:
        if level not in ("none", "pii", "strict"):
            raise ValueError(level)
        self.level = level

    def _patterns(self) -> list[tuple[str, re.Pattern[str]]]:
        if self.level == "none":
            return []
        pats = list(_PATTERNS["pii"])
        if self.level == "strict":
            pats = _PATTERNS["strict"] + pats
        return pats

    def redact(self, text: str, mapping: dict[str, str] | None = None) -> RedactionResult:
        mapping = dict(mapping or {})
        reverse = {v: k for k, v in mapping.items()}
        counters: Counter[str] = Counter(k.strip("[]").rsplit("_", 1)[0] for k in mapping)

        def token_for(kind: str, value: str) -> str:
            if value in reverse:
                return reverse[value]
            counters[kind] += 1
            tok = f"[{kind}_{counters[kind]}]"
            mapping[tok], reverse[value] = value, tok
            return tok

        for kind, pat in self._patterns():
            def repl(m: re.Match[str], kind: str = kind) -> str:
                if m.lastindex:  # redact only the captured identifier, keep the label
                    value = m.group(1)
                    return m.group(0).replace(value, token_for(kind, value))
                value = m.group(0)
                if kind == "PHONE" and sum(c.isdigit() for c in value) < 8:
                    return value  # avoid eating quantities / HS codes
                if kind == "CARD" and not _luhn(re.sub(r"\D", "", value)):
                    return value
                return token_for(kind, value)

            text = pat.sub(repl, text)
        return RedactionResult(text=text, mapping=mapping)


def _luhn(digits: str) -> bool:
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d * 2 > 9 else d * 2
        total += d
    return total % 10 == 0


def restore(obj: Any, mapping: dict[str, str]) -> Any:
    """Replace tokens in any JSON-like structure with the original values."""
    if not mapping:
        return obj
    if isinstance(obj, str):
        for tok, val in mapping.items():
            obj = obj.replace(tok, val)
        return obj
    if isinstance(obj, list):
        return [restore(x, mapping) for x in obj]
    if isinstance(obj, dict):
        return {k: restore(v, mapping) for k, v in obj.items()}
    return obj
