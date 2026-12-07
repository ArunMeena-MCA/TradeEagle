"""Shared constants and comparison helpers for the verification rulebook."""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

from te_domain.documents import DocType
from te_domain.normalize import normalize_text
from te_domain.swift_mt700 import is_bic

from te_rules.matching import same_party, same_place
from te_rules.verification.framework import PackContext, VDoc, raw, val

CREDIT = (DocType.DOCUMENTARY_CREDIT, DocType.LC_APPLICATION)  # documents that state the credit terms
PRE_ISSUANCE = (DocType.DOCUMENTARY_CREDIT, DocType.LC_APPLICATION, DocType.PROFORMA_INVOICE, DocType.IMPORT_PERMIT,
                DocType.TRADE_LICENCE, DocType.BOARD_RESOLUTION)
SHIPMENT = (DocType.COMMERCIAL_INVOICE, DocType.PACKING_LIST, DocType.BILL_OF_LADING, DocType.AIR_WAYBILL,
            DocType.INSURANCE_DOCUMENT, DocType.CERTIFICATE_OF_ORIGIN, DocType.INSPECTION_CERTIFICATE,
            DocType.DRAFT_BILL_OF_EXCHANGE, DocType.WEIGHT_LIST, DocType.BENEFICIARY_CERTIFICATE)
ALL_KNOWN = PRE_ISSUANCE + SHIPMENT
TRANSPORT = (DocType.BILL_OF_LADING, DocType.AIR_WAYBILL)

__all__ = ["ALL_KNOWN", "CREDIT", "PRE_ISSUANCE", "SHIPMENT", "TRANSPORT", "contains", "is_bic", "issuing_bank_name",
           "lc_text", "norm_ref", "same_party", "same_place", "shipment_date", "tolerance_pct"]


def container_check_digit_ok(number: str) -> bool | None:
    """ISO 6346: 4 letters + 6 digits + check digit. None if it is not a container number at all."""
    c = re.sub(r"[^A-Z0-9]", "", number.upper())
    if not re.fullmatch(r"[A-Z]{4}\d{7}", c):
        return None
    values, v = {}, 10
    for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        if v % 11 == 0:
            v += 1
        values[ch] = v
        v += 1
    total = sum((values[ch] if ch.isalpha() else int(ch)) * (2 ** i) for i, ch in enumerate(c[:10]))
    return (total % 11) % 10 == int(c[10])


def norm_ref(s: str | None) -> str:
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def contains(haystack: str | None, needle: str | None) -> bool:
    return bool(needle) and normalize_text(needle) in normalize_text(haystack)


def lc_text(ctx: PackContext) -> str:
    """Requirements text of the credit (documents required + conditions + full application text)."""
    d = ctx.lc_doc
    if d is None:
        return ""
    lc = ctx.lc
    parts = [lc.documents_required.raw or "", lc.additional_conditions.raw or ""] if lc else []
    return "\n".join([*parts, d.text or ""])


def tolerance_pct(ctx: PackContext) -> Decimal:
    lc = ctx.lc
    # value first: the MT700 parser normalises 39A '10/10' to '+10% / -10%'
    t = (lc.tolerance.value or lc.tolerance.raw if lc else None) or ""
    m = re.search(r"(\d{1,2}(?:\.\d+)?)\s*(%|PCT|PERCENT)", t.upper())
    if m:
        return Decimal(m.group(1))
    from te_rules.verification.rules.credit import amount_about  # local: credit.py imports this module

    return Decimal(10) if amount_about(ctx) else Decimal(0)  # "about" the amount: 10 % (UCP 600 30(a))


def shipment_date(ctx: PackContext) -> tuple[date | None, VDoc | None]:
    bl = ctx.first(DocType.BILL_OF_LADING)
    if bl is not None:
        d = val(bl, "on_board_date") or val(bl, "issue_date")
        if d:
            return d, bl
    awb = ctx.first(DocType.AIR_WAYBILL)
    if awb is not None:
        d = val(awb, "flight_date") or val(awb, "issue_date")
        if d:
            return d, awb
    return None, None


def issuing_bank_name(ctx: PackContext) -> str | None:
    """The issuing bank by name. An MT700 names it only by BIC (header), so the LC application's name is used."""
    for d in (ctx.lc_doc, ctx.first(DocType.LC_APPLICATION)):
        v = raw(d, "issuing_bank") if d is not None else None
        if v and not is_bic(v):
            return v
    return None
