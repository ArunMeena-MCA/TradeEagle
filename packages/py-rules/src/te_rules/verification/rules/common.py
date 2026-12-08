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
           "lc_text", "norm_ref", "peers", "same_document", "same_party", "same_place", "shipment_date",
           "signature_evidence", "tolerance_pct"]

# Text that shows a document was actually signed or authenticated, as opposed to a printed signature box.
_SIGNED_MARK = re.compile(r"DIGITALLY SIGNED|ELECTRONICALLY SIGNED|E-SIGNED|SIGNED BY\s+[A-Z]|\bSD/-|\(SD\.?\)", re.I)
# Captions printed on a blank form: they show where a signature goes, not that one is there.
_SIGNATURE_BLOCK = re.compile(r"AUTHORI[SZ]ED (SIGNATORY|SIGNATURE)|SIGNATURE|SIGNED (AS|FOR)\b|"
                              r"\bAS (THE )?(CARRIER|MASTER)\b|AGENT (FOR|ON BEHALF OF)", re.I)


def signature_evidence(d: VDoc) -> tuple[str, str | None]:
    """('signed', evidence) | ('block', caption) | ('none', None).

    A text layer cannot show handwriting or an image of a signature, so a printed caption such as 'AUTHORISED
    SIGNATORY' or 'Carrier signature' only proves there is a place for one ('block')."""
    for s in (raw(d, "signatory_name"), raw(d, "signed")):
        if s and (_SIGNED_MARK.search(s) or not _SIGNATURE_BLOCK.search(s)):
            return "signed", s.strip()
    text = d.text or ""
    if m := _SIGNED_MARK.search(text):
        return "signed", next(ln.strip() for ln in text.splitlines() if m.group(0) in ln)
    for s in (raw(d, "signed"), raw(d, "signatory_name")):
        if s:
            return "block", " ".join(s.split())
    if m := _SIGNATURE_BLOCK.search(text):
        return "block", next(ln.strip() for ln in text.splitlines() if m.group(0) in ln)
    return "none", None


def same_document(a: VDoc, b: VDoc) -> bool:
    """True when two entries of a pack are the same document presented more than once: the same page of an identical
    file, or the same document type with the same document number (e.g. a PDF and a scan of one B/L)."""
    if a.id == b.id:
        return False
    if a.sha256 and a.sha256 == b.sha256 and a.page_from == b.page_from:
        return True
    if a.doc_type == b.doc_type and a.doc_type != DocType.OTHER:
        na_, nb = norm_ref(raw(a, "document_number")), norm_ref(raw(b, "document_number"))
        return bool(na_) and na_ == nb
    return False


def peers(ctx: PackContext, d: VDoc) -> list[VDoc]:
    """The other documents of the pack, without further copies of this same document - comparing a document with a
    copy of itself proves nothing."""
    return [o for o in ctx.docs if o.id != d.id and not same_document(d, o)]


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
