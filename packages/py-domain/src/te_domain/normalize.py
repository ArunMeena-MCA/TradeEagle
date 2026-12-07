"""Deterministic normalisers. LLMs return values *as printed*; these functions turn them into typed values.

Keeping normalisation in code (not in the prompt) makes it testable, explainable and model-independent.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from dateutil import parser as dateparser

ISO_CURRENCIES = {
    "USD", "EUR", "GBP", "JPY", "CNY", "INR", "AED", "SAR", "SGD", "HKD", "CHF", "AUD", "CAD", "BDT", "LKR",
    "NPR", "PKR", "KRW", "THB", "MYR", "IDR", "VND", "ZAR", "TRY", "BRL", "MXN", "QAR", "KWD", "OMR", "BHD",
}
_CURRENCY_ALIASES = {"US$": "USD", "U.S.$": "USD", "US DOLLARS": "USD", "USD.": "USD", "€": "EUR", "EURO": "EUR",
                     "EUROS": "EUR", "£": "GBP", "¥": "JPY", "RS": "INR", "RS.": "INR", "₹": "INR",
                     "RUPEES": "INR", "DHS": "AED"}

INCOTERMS = {"EXW", "FCA", "FAS", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP", "C&F", "CNF"}

_WORD_NUMBERS = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5, "SIX": 6, "SEVEN": 7, "EIGHT": 8,
                 "NINE": 9, "TEN": 10, "SINGLE": 1, "DUPLICATE": 2, "TRIPLICATE": 3, "QUADRUPLICATE": 4}


def parse_amount(text: str | None) -> Decimal | None:
    """Parse '1,234,567.89', '1.234.567,89', '1 234 567,89', 'USD 12,500.00', '125000,' (SWIFT)."""
    if text is None:
        return None
    s = re.sub(r"[^\d,.\-]", "", str(text))
    if not s or not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):  # 1.234,56
            s = s.replace(".", "").replace(",", ".")
        else:  # 1,234.56
            s = s.replace(",", "")
    elif "," in s:
        head, _, tail = s.rpartition(",")
        if len(tail) in (0, 1, 2) or (s.count(",") == 1 and len(tail) != 3):
            s = head.replace(",", "") + "." + (tail or "0")  # decimal comma (SWIFT style)
        else:
            s = s.replace(",", "")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    try:
        return Decimal(s.rstrip("."))
    except InvalidOperation:
        return None


def parse_currency(text: str | None) -> str | None:
    if not text:
        return None
    t = text.strip().upper()
    for alias, iso in sorted(_CURRENCY_ALIASES.items(), key=lambda kv: -len(kv[0])):
        if alias in t:
            return iso
    m = re.search(r"\b([A-Z]{3})\b", t)
    if m and m.group(1) in ISO_CURRENCIES:
        return m.group(1)
    return None


def parse_swift_date(yymmdd: str) -> date | None:
    m = re.fullmatch(r"(\d{2})(\d{2})(\d{2})", yymmdd.strip())
    if not m:
        return None
    yy, mm, dd = (int(x) for x in m.groups())
    try:
        return date(2000 + yy if yy < 80 else 1900 + yy, mm, dd)
    except ValueError:
        return None


def parse_date(text: str | None, *, dayfirst: bool = True) -> date | None:
    """Parse dates as printed on trade documents. Ambiguous numeric dates default to day-first (ISBP A11 notes
    that dates may be expressed in any format provided they are unambiguous; ambiguity is flagged by callers)."""
    if not text:
        return None
    t = text.strip()
    if re.fullmatch(r"\d{6}", t):
        return parse_swift_date(t)
    if re.fullmatch(r"\d{8}", t):
        try:
            return datetime.strptime(t, "%Y%m%d").date()
        except ValueError:
            return None
    t = re.sub(r"(\d)(ST|ND|RD|TH)\b", r"\1", t, flags=re.IGNORECASE)
    try:
        return dateparser.parse(t, dayfirst=dayfirst, fuzzy=True).date()
    except (ValueError, OverflowError):
        return None


def is_ambiguous_numeric_date(text: str) -> bool:
    m = re.fullmatch(r"\s*(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})\s*", text or "")
    return bool(m) and int(m.group(1)) <= 12 and int(m.group(2)) <= 12 and m.group(1) != m.group(2)


def parse_count(text: str | None) -> int | None:
    """'THREE (3)', '3/3', 'TRIPLICATE', '2 ORIGINALS' -> int."""
    if not text:
        return None
    t = text.upper()
    m = re.search(r"\((\d+)\)", t) or re.search(r"\b(\d+)\s*/\s*\d+\b", t) or re.search(r"\b(\d+)\b", t)
    if m:
        return int(m.group(1))
    for w, n in _WORD_NUMBERS.items():
        if re.search(rf"\b{w}\b", t):
            return n
    return None


_LEGAL_SUFFIXES = re.compile(
    r"\b(PVT|PRIVATE|LTD|LIMITED|LLC|INC|CORP|CORPORATION|CO|COMPANY|GMBH|SA|PLC|FZE|FZCO|LLP)\b")


def normalize_text(text: str | None) -> str:
    if not text:
        return ""
    t = unicodedata.normalize("NFKC", text).upper()
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


# Generally recognised abbreviations and their spelled-out form are equivalent (ISBP 745 A1).
_ABBREVIATIONS = {
    "INTL": "INTERNATIONAL", "INTERNATL": "INTERNATIONAL", "NATL": "NATIONAL", "MFG": "MANUFACTURING",
    "MFR": "MANUFACTURER", "MFRS": "MANUFACTURERS", "INDS": "INDUSTRIES", "BROS": "BROTHERS", "TRDG": "TRADING",
    "EXPTS": "EXPORTS", "IMPTS": "IMPORTS", "ENGG": "ENGINEERING", "ENTS": "ENTERPRISES", "SVCS": "SERVICES",
    "SVC": "SERVICE", "MKTG": "MARKETING", "ASSOC": "ASSOCIATES", "DEPT": "DEPARTMENT", "MGMT": "MANAGEMENT",
    "HLDGS": "HOLDINGS", "SOLNS": "SOLUTIONS", "DISTRS": "DISTRIBUTORS",
}  # ambiguous short forms (IND, INV, EXP, GEN ...) are deliberately left out


def normalize_name(text: str | None) -> str:
    """For party-name comparison: upper, no punctuation, legal suffixes and 'and' removed, abbreviations expanded."""
    t = normalize_text((text or "").replace("&", " AND "))
    t = re.sub(r"\b(?:[A-Z] )+[A-Z]\b", lambda m: m.group(0).replace(" ", ""), t)  # "F Z E" -> "FZE"
    t = " ".join(_ABBREVIATIONS.get(w, w) for w in t.split() if w != "AND")
    t = _LEGAL_SUFFIXES.sub(" ", t)  # punctuation already stripped by normalize_text
    return re.sub(r"\s+", " ", t).strip()


def detect_incoterm(text: str | None) -> tuple[str | None, str | None]:
    """Return (term, named place) e.g. ('CIF', 'NHAVA SHEVA') from 'CIF NHAVA SHEVA INCOTERMS 2020'."""
    if not text:
        return None, None
    t = text.upper().replace("C AND F", "CFR")
    m = re.search(r"\b(EXW|FCA|FAS|FOB|CFR|C&F|CNF|CIF|CPT|CIP|DAP|DPU|DDP)\b[\s,]*([A-Z][A-Z .\-]{1,40})?", t)
    if not m:
        return None, None
    term = {"C&F": "CFR", "CNF": "CFR"}.get(m.group(1), m.group(1))
    place = (m.group(2) or "").strip()
    place = re.split(r"\b(INCOTERMS?|PORT|AS PER|ORIGIN)\b", place)[0].strip(" ,.-") or None
    return term, place


def parse_quantity(text: str | None) -> tuple[Decimal | None, str | None]:
    """'25,000 KGS' -> (25000, 'KG'); '1,200 PCS' -> (1200, 'PCS')."""
    if not text:
        return None, None
    m = re.search(r"([\d.,]+)\s*([A-Za-z]+)?", text)
    if not m:
        return None, None
    qty = parse_amount(m.group(1))
    unit = (m.group(2) or "").upper() or None
    unit = {"KGS": "KG", "KILOS": "KG", "KILOGRAMS": "KG", "MT": "MT", "MTS": "MT", "TONS": "MT",
            "PIECES": "PCS", "PC": "PCS", "NOS": "PCS", "UNITS": "PCS"}.get(unit or "", unit)
    return qty, unit
