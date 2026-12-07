"""SWIFT MT700 (Issue of a Documentary Credit) -> DocumentaryCredit, deterministically (no LLM).

The issued credit is the source of truth for every check, so it is read by rules, not by a model:

- ``MT700_TAGS`` is the tag -> field mapping (one row per field of the message, SWIFT SR 2023 layout). It is also
  exported to docs/mt700-mapping.md and used to label fields in the UI.
- ``parse_mt700(lines)`` reads a FIN message (``:20:ILC123``), with or without the ``{1:}{2:}{4: ... -}``
  envelope, or a bank print-out where each tag carries its name (``20: Documentary Credit Number``). Continuation
  messages (MT701: 45B / 46B / 47B) in the same text are appended to 45A / 46A / 47A.
- Every value keeps the text lines it came from, so the UI can highlight it on the rendered page.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from te_domain.common import BBox, Evidenced
from te_domain.documents import DocumentaryCredit
from te_domain.normalize import detect_incoterm


@dataclass(frozen=True)
class TagSpec:
    tag: str  # "41a" = any letter option (41A, 41D)
    name: str  # SWIFT field name
    status: str  # M = mandatory, O = optional
    fields: tuple[str, ...]  # DocumentaryCredit fields filled from it
    used_for: str  # what the platform checks with it


MT700_TAGS: tuple[TagSpec, ...] = (
    TagSpec("27", "Sequence of Total", "M", ("sequence_of_total",), "Completeness (all MT701 parts present)"),
    TagSpec("40A", "Form of Documentary Credit", "M", ("form_of_credit",),
            "Irrevocable / transferable - transferred-credit rules for the invoice issuer (UCP 38)"),
    TagSpec("20", "Documentary Credit Number", "M", ("document_number", "lc_number_reference"),
            "Credit number quoted on every shipment document (VR-010) and on the draft (VR-055)"),
    TagSpec("23", "Reference to Pre-Advice", "O", ("pre_advice_reference",), "Information"),
    TagSpec("31C", "Date of Issue", "M", ("issue_date",),
            "LC dates coherent (VR-020); KYC documents valid / board resolution passed before issue"),
    TagSpec("40E", "Applicable Rules", "M", ("applicable_rules",), "Confirms UCP 600 applies (VR-018)"),
    TagSpec("31D", "Date and Place of Expiry", "M", ("expiry_date", "expiry_place"),
            "Presentation by expiry, at the place of expiry (VR-049)"),
    TagSpec("51a", "Applicant Bank", "O", ("applicant_bank",), "Information"),
    TagSpec("50", "Applicant", "M", ("applicant_name", "applicant_address"),
            "Invoice made out to the applicant (VR-040), notify party (VR-046/062), licence/permit holder (KYC)"),
    TagSpec("59", "Beneficiary", "M", ("beneficiary_account", "beneficiary_name", "beneficiary_address"),
            "Invoice issuer (VR-040), shipper/exporter/drawer (VR-062), screening (VR-063)"),
    TagSpec("32B", "Currency Code, Amount", "M", ("currency", "amount"),
            "Invoice and draft within the credit amount and currency (VR-041/055), insurance base (VR-050)"),
    TagSpec("39A", "Percentage Credit Amount Tolerance", "O", ("tolerance",),
            "Upper limit of the drawing; lower limit when partial drawings are prohibited (VR-041/069)"),
    TagSpec("39C", "Additional Amounts Covered", "O", ("additional_amounts",), "Information for the examiner"),
    TagSpec("41a", "Available With ... By ...", "M", ("available_with", "available_by"),
            "Nominated bank and type of availability (sight, acceptance, negotiation, deferred, mixed)"),
    TagSpec("42C", "Drafts at ...", "O", ("drafts_at",), "Draft tenor (VR-055); a draft becomes a required document"),
    TagSpec("42a", "Drawee", "O", ("drawee",), "Draft drawn on this bank (VR-055)"),
    TagSpec("42M", "Mixed Payment Details", "O", ("mixed_payment_details",), "Information for the examiner"),
    TagSpec("42P", "Negotiation/Deferred Payment Details", "O", ("deferred_payment_details",),
            "Information for the examiner"),
    TagSpec("43P", "Partial Shipments", "O", ("partial_shipments",), "Partial shipments / drawings (VR-069)"),
    TagSpec("43T", "Transhipment", "O", ("transhipment",), "Transhipment clauses on the transport document"),
    TagSpec("44A", "Place of Taking in Charge/Dispatch from .../Place of Receipt", "O", ("place_of_receipt",),
            "Multimodal / receipt place on the transport document"),
    TagSpec("44E", "Port of Loading/Airport of Departure", "O", ("port_of_loading",),
            "B/L and AWB ports (VR-045/066), insurance route (VR-067), other documents (VR-064)"),
    TagSpec("44F", "Port of Discharge/Airport of Destination", "O", ("port_of_discharge",),
            "B/L and AWB ports (VR-045/066), insurance route (VR-067), other documents (VR-064)"),
    TagSpec("44B", "Place of Final Destination/For Transportation to.../Place of Delivery", "O",
            ("place_of_delivery",), "Multimodal / delivery place on the transport document"),
    TagSpec("44C", "Latest Date of Shipment", "O", ("latest_shipment_date",),
            "Shipped on time (VR-044); LC dates coherent (VR-020)"),
    TagSpec("44D", "Shipment Period", "O", ("shipment_period",), "Shipment within the period (examiner)"),
    TagSpec("45A", "Description of Goods and/or Services", "O",
            ("goods_description", "incoterm", "incoterm_place", "country_of_origin", "proforma_reference"),
            "Invoice goods, unit prices and trade term (VR-042/043), quantity tolerance (VR-068), origin "
            "(VR-053/064), proforma (VR-023-025)"),
    TagSpec("46A", "Documents Required", "O", ("documents_required", "insurance_coverage_pct"),
            "All stipulated documents, originals/copies (VR-056/057), signatures (VR-006), B/L consignee and "
            "freight (VR-046/047), insurance cover (VR-050/052), CO issuer/form (VR-053), certificates (VR-071)"),
    TagSpec("47A", "Additional Conditions", "O", ("additional_conditions",),
            "Third-party documents (VR-062), transferable, instalments (VR-069) and other conditions"),
    TagSpec("49G", "Special Payment Conditions for Beneficiary", "O", ("special_payment_conditions_beneficiary",),
            "Information for the examiner"),
    TagSpec("49H", "Special Payment Conditions for Bank Only", "O", ("special_payment_conditions_bank",),
            "Information for the examiner"),
    TagSpec("71D", "Charges", "O", ("charges",), "Information (deducted charges on the draft / invoice)"),
    TagSpec("48", "Period for Presentation in Days", "O", ("presentation_period_days", "presentation_period"),
            "Presentation period after shipment, default 21 days (VR-049)"),
    TagSpec("49", "Confirmation Instructions", "M", ("confirmation_instructions",), "Information"),
    TagSpec("58a", "Requested Confirmation Party", "O", ("requested_confirmation_party",), "Information"),
    TagSpec("53a", "Reimbursing Bank", "O", ("reimbursing_bank",), "Information"),
    TagSpec("78", "Instructions to the Paying/Accepting/Negotiating Bank", "O", ("instructions_to_bank",),
            "Information for the examiner"),
    TagSpec("57a", "'Advise Through' Bank", "O", ("advise_through_bank",), "Information"),
    TagSpec("72Z", "Sender to Receiver Information", "O", ("sender_to_receiver_info",), "Information"),
)
# MT701 continuation fields, appended to the MT700 field of the same number
CONTINUATION = {"45B": "45A", "46B": "46A", "47B": "47A"}
HEADER_FIELDS = {"sender_bic": "Header block 1/2: sender (issuing bank)",
                 "receiver_bic": "Header block 2: receiver (advising bank)",
                 "issuing_bank": "Header: sender BIC", "advising_bank": "Header: receiver BIC"}

_SPEC = {s.tag.upper(): s for s in MT700_TAGS}  # "41a" is stored as "41A"
FIELD_TAGS: dict[str, str] = {f: s.tag for s in MT700_TAGS for f in s.fields}  # field -> tag, for UI labels


def spec_for(tag: str) -> TagSpec | None:
    """'41D' -> 41a (letter option), '45B' -> 45A (MT701 continuation), '44G' -> None (not an MT700 field)."""
    t = CONTINUATION.get(tag.upper(), tag.upper())
    if t in _SPEC:
        return _SPEC[t]
    alt = _SPEC.get(t[:2] + "A")
    return alt if alt is not None and alt.tag.endswith("a") and len(t) == 3 else None


# ---------------------------------------------------------------- input lines
@dataclass
class SrcLine:
    key: str | None
    page_no: int | None
    bbox: BBox | None
    text: str


def lines_from_text(text: str) -> list[SrcLine]:
    return [SrcLine(None, None, None, t) for t in text.splitlines()]


@dataclass
class Field_:
    tag: str  # as written, e.g. "41D"
    lines: list[SrcLine] = field(default_factory=list)  # value lines (label stripped)

    @property
    def text(self) -> str:
        return "\n".join(ln.text for ln in self.lines).strip()


_TAG_LINE = re.compile(r"^\s*(?::|F)?(\d{2}[A-Za-z]?)\s*:\s?(.*)$")
_END = re.compile(r"^\s*-\}|^\s*\{5:|^\s*-\s*$")


def _strip_label(spec: TagSpec | None, rest: str) -> str:
    """Remove a printed field name: '20: Documentary Credit Number: ILC1' / '20: DOCUMENTARY CREDIT NUMBER'."""
    if spec is None:
        return rest
    words = set(re.findall(r"[A-Z]{3,}", spec.name.upper()))
    m = re.match(r"^\s*([A-Za-z][A-Za-z /'&().,-]{2,90}?)\s*(?::|\s{2,}|$)\s*(.*)$", rest)
    if m and words:
        label_words = set(re.findall(r"[A-Z]{3,}", m.group(1).upper()))
        if label_words and len(label_words & words) >= max(1, (len(label_words) + 1) // 2):
            return m.group(2)
    return rest


def split_fields(lines: Sequence[SrcLine]) -> list[Field_]:
    fields_: list[Field_] = []
    cur: Field_ | None = None
    in_body = True
    for ln in lines:
        raw = ln.text
        if raw.strip().startswith("{4:"):
            in_body = True
            raw = raw.split("{4:", 1)[1]
            if not raw.strip():
                continue
        if _END.match(raw):
            cur = None
            continue
        m = _TAG_LINE.match(raw)
        if m and spec_for(m.group(1)) is not None:
            tag = m.group(1).upper()
            cur = Field_(tag)
            fields_.append(cur)
            rest = _strip_label(spec_for(tag), m.group(2))
            if rest.strip():
                cur.lines.append(SrcLine(ln.key, ln.page_no, ln.bbox, rest.rstrip()))
        elif cur is not None and in_body and raw.strip():
            cur.lines.append(SrcLine(ln.key, ln.page_no, ln.bbox, raw.rstrip()))
    return fields_


def looks_like_mt700(text: str) -> bool:
    if re.search(r"\{2:[IO]700", text):
        return True
    tags = {m.group(1).upper() for ln in text.splitlines() if (m := _TAG_LINE.match(ln))}
    return len(tags & {"20", "31C", "31D", "32B", "40A", "50", "59", "40E"}) >= 4 and bool(
        re.search(r"MT\s?700|DOCUMENTARY CREDIT|:40A:|40A\s*:", text, re.I))


# ---------------------------------------------------------------- value parsing
def _yymmdd(s: str) -> date | None:
    m = re.match(r"\s*(\d{2})(\d{2})(\d{2})", s)
    if not m:
        return None
    try:
        return date(2000 + int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def _swift_amount(s: str) -> Decimal | None:
    m = re.search(r"(\d[\d.]*,?\d*)", s.replace(" ", ""))
    if not m:
        return None
    try:
        return Decimal(m.group(1).replace(".", "").replace(",", ".").rstrip("."))
    except InvalidOperation:
        return None


_BIC = re.compile(r"^[A-Z]{6}[A-Z0-9]{2}(?:[A-Z0-9]{3})?$")


def is_bic(s: str | None) -> bool:
    return bool(s) and bool(_BIC.match((s or "").strip().upper()))


def _lt_to_bic(lt: str) -> str:
    """12-character logical terminal (BIC8 + LT code + branch) -> BIC11."""
    return lt[:8] + lt[9:12] if len(lt) == 12 else lt


def _envelope(text: str) -> tuple[str | None, str | None]:
    b1 = re.search(r"\{1:F01([A-Z0-9]{12})", text)
    if m := re.search(r"\{2:I700([A-Z0-9]{12})", text):
        return (_lt_to_bic(b1.group(1)) if b1 else None), _lt_to_bic(m.group(1))
    if m := re.search(r"\{2:O700\d{10}([A-Z0-9]{12})", text):
        return _lt_to_bic(m.group(1)), (_lt_to_bic(b1.group(1)) if b1 else None)
    return None, None


# ---------------------------------------------------------------- evidence
def _ev(value: Any, lines: Iterable[SrcLine], tag: str, raw: str | None = None, note: str | None = None
        ) -> Evidenced[Any]:
    lines = [ln for ln in lines if ln.text.strip()]
    keys = [ln.key for ln in lines if ln.key]
    boxes = [ln.bbox for ln in lines if ln.bbox]
    pages = [ln.page_no for ln in lines if ln.page_no]
    bbox = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes),
            max(b[3] for b in boxes)) if boxes else None
    text = raw if raw is not None else "\n".join(ln.text.strip() for ln in lines)
    return Evidenced(raw=text or None, value=value, line_keys=keys, page_no=pages[0] if pages else None, bbox=bbox,
                     confidence=1.0, grounding_score=1.0, note=note or f"MT700 field {tag}")


def _name_and_rest(lines: list[SrcLine]) -> tuple[list[SrcLine], list[SrcLine], list[SrcLine]]:
    """(account line, name line, address lines) for 50 / 59 / 41D / 42D style party fields."""
    acct = [ln for ln in lines[:1] if ln.text.strip().startswith("/")]
    rest = lines[len(acct):]
    return acct, rest[:1], rest[1:]


# ---------------------------------------------------------------- parse
def parse_mt700(lines: Sequence[SrcLine]) -> DocumentaryCredit:
    text = "\n".join(ln.text for ln in lines)
    found = split_fields(lines)
    by: dict[str, Field_] = {}  # keyed by the spec tag: "41a", "45A" ...
    warnings: list[str] = []
    for f in found:
        spec = spec_for(f.tag)
        if spec is None:
            continue
        if f.tag in CONTINUATION and spec.tag in by:
            by[spec.tag].lines.extend(f.lines)  # MT701 continuation of 45A / 46A / 47A
        elif spec.tag in by:
            warnings.append(f"Field {f.tag} appears more than once; the first one is used.")
        else:
            by[spec.tag] = f
    cr = DocumentaryCredit()
    put: dict[str, Evidenced[Any]] = {}

    def s(tag: str, name: str, value: Any = None, lines_: list[SrcLine] | None = None, raw: str | None = None
          ) -> None:
        f = by.get(tag)
        if f is None:
            return
        ls = f.lines if lines_ is None else lines_
        if not ls:
            return
        txt = "\n".join(ln.text.strip() for ln in ls)
        put[name] = _ev(value if value is not None else txt, ls, f.tag, raw)

    for tag, name in (("27", "sequence_of_total"), ("40A", "form_of_credit"), ("23", "pre_advice_reference"),
                      ("40E", "applicable_rules"), ("39C", "additional_amounts"), ("42C", "drafts_at"),
                      ("42M", "mixed_payment_details"), ("42P", "deferred_payment_details"),
                      ("43P", "partial_shipments"), ("43T", "transhipment"), ("44A", "place_of_receipt"),
                      ("44E", "port_of_loading"), ("44F", "port_of_discharge"), ("44B", "place_of_delivery"),
                      ("44D", "shipment_period"), ("45A", "goods_description"), ("46A", "documents_required"),
                      ("47A", "additional_conditions"), ("49G", "special_payment_conditions_beneficiary"),
                      ("49H", "special_payment_conditions_bank"), ("71D", "charges"),
                      ("49", "confirmation_instructions"), ("78", "instructions_to_bank"),
                      ("72Z", "sender_to_receiver_info"), ("51a", "applicant_bank"), ("53a", "reimbursing_bank"),
                      ("57a", "advise_through_bank"), ("58a", "requested_confirmation_party"), ("42a", "drawee")):
        s(tag, name)
    if f := by.get("20"):
        s("20", "document_number", f.text.split()[0] if f.text else None)
        s("20", "lc_number_reference", f.text.split()[0] if f.text else None)
    if (f := by.get("31C")) and f.lines:
        d = _yymmdd(f.text)
        if d is None:
            warnings.append(f"31C date of issue '{f.text}' is not YYMMDD.")
        put["issue_date"] = _ev(d, f.lines, f.tag, f.text)  # value None when unreadable, never the raw text
    if (f := by.get("31D")) and f.lines:
        d = _yymmdd(f.text)
        if d is None:
            warnings.append(f"31D expiry '{f.text}' does not start with a YYMMDD date.")
        put["expiry_date"] = _ev(d, f.lines, f.tag, f.text[:6] if d else f.text)
        place = re.sub(r"^\s*\d{6}\s*", "", f.text).strip()
        if place:
            put["expiry_place"] = _ev(place, f.lines, "31D", raw=place)
    for tag, prefix in (("50", "applicant"), ("59", "beneficiary")):
        if (f := by.get(tag)) and f.lines:
            acct, name, addr = _name_and_rest(f.lines)
            if acct:
                put[f"{prefix}_account"] = _ev(acct[0].text.strip().lstrip("/"), acct, tag)
            if name:
                put[f"{prefix}_name"] = _ev(name[0].text.strip(), name, tag)
            if addr:
                put[f"{prefix}_address"] = _ev(", ".join(ln.text.strip() for ln in addr), addr, tag)
    if (f := by.get("32B")) and f.lines:
        m = re.match(r"\s*([A-Z]{3})\s*([\d.,\s]+)", f.text)
        if m:
            put["currency"] = _ev(m.group(1), f.lines, "32B", raw=m.group(1))
            put["amount"] = _ev(_swift_amount(m.group(2)), f.lines, "32B", raw=m.group(2).strip())
        else:
            warnings.append(f"32B '{f.text}' is not 'CCY amount'.")
    if (f := by.get("39A")) and f.lines:
        m = re.match(r"\s*(\d{1,2})\s*/\s*(\d{1,2})", f.text)
        s("39A", "tolerance", f"+{m.group(1)}% / -{m.group(2)}%" if m else None)
        if not m:
            warnings.append(f"39A tolerance '{f.text}' is not 'nn/nn'.")
    if (f := by.get("41a")) and f.lines:
        by_line = [ln for ln in f.lines if re.match(r"\s*BY\s", ln.text, re.I)]
        with_lines = [ln for ln in f.lines if ln not in by_line]
        if with_lines:
            put["available_with"] = _ev(" ".join(ln.text.strip() for ln in with_lines), with_lines, f.tag)
        if by_line:
            put["available_by"] = _ev(by_line[0].text.strip().upper(), by_line, f.tag)
        else:
            warnings.append("41a has no 'BY ...' line (payment, acceptance, negotiation, deferred, mixed).")
    if (f := by.get("44C")) and f.lines:
        d = _yymmdd(f.text)
        if d is None:
            warnings.append(f"44C latest shipment '{f.text}' is not YYMMDD.")
        put["latest_shipment_date"] = _ev(d, f.lines, f.tag, f.text)
    if (f := by.get("48")) and f.lines:
        m = re.match(r"\s*(\d{1,3})", f.text)
        s("48", "presentation_period_days", int(m.group(1)) if m else None)
        s("48", "presentation_period")
    # values the credit states inside free text
    if (f := by.get("45A")) and f.lines:
        term, place = detect_incoterm(f.text)
        for ln in f.lines:
            if term and re.search(rf"\b{term}\b", ln.text.upper()):
                put["incoterm"] = _ev(term, [ln], "45A", raw=term)
                if place:
                    put["incoterm_place"] = _ev(place.title(), [ln], "45A", raw=place)
                break
        for ln in f.lines:
            if m := re.search(r"(?:COUNTRY OF )?ORIGIN\s*:?\s*([A-Z][A-Z ]{2,30}?)(?:[.,;]|$)|\b([A-Z]{4,}) ORIGIN\b",
                              ln.text.upper()):
                put["country_of_origin"] = _ev((m.group(1) or m.group(2)).strip().title(), [ln], "45A")
                break
        for ln in f.lines:
            if m := re.search(r"PRO[- ]?FORMA(?: INVOICE)?\s*(?:NO\.?|NUMBER|REF\.?)?\s*:?\s*([A-Z0-9][A-Z0-9/.-]{3,})",
                              ln.text.upper()):
                put["proforma_reference"] = _ev(m.group(1).rstrip("."), [ln], "45A")
                break
    if (f := by.get("46A")) and f.lines:
        for ln in f.lines:
            if m := re.search(r"(\d{3})\s*(?:%|PCT|PERCENT)", ln.text.upper()):
                if "INSUR" in text.upper():
                    put["insurance_coverage_pct"] = _ev(Decimal(m.group(1)), [ln], "46A", raw=m.group(0))
                    break
    sender, receiver = _envelope(text)
    if sender:
        put["sender_bic"] = Evidenced(raw=sender, value=sender, confidence=1.0, grounding_score=1.0,
                                      note=HEADER_FIELDS["sender_bic"])
        put["issuing_bank"] = Evidenced(raw=sender, value=sender, confidence=1.0, grounding_score=1.0,
                                        note=HEADER_FIELDS["issuing_bank"])
    if receiver:
        put["receiver_bic"] = Evidenced(raw=receiver, value=receiver, confidence=1.0, grounding_score=1.0,
                                        note=HEADER_FIELDS["receiver_bic"])
        put["advising_bank"] = Evidenced(raw=receiver, value=receiver, confidence=1.0, grounding_score=1.0,
                                         note=HEADER_FIELDS["advising_bank"])
    put["title"] = Evidenced(raw="MT700 Issue of a Documentary Credit", value="MT700 Issue of a Documentary Credit",
                             confidence=1.0, grounding_score=1.0, note="message type")
    put["signed"] = Evidenced(raw="SWIFT authenticated message", value=True, confidence=1.0, grounding_score=1.0,
                              note="a SWIFT message is authenticated by the network, not signed")
    for k, v in put.items():
        setattr(cr, k, v)
    cr.swift_tags = [f.tag for f in found]
    cr.swift_warnings = warnings
    return cr


def mapping_rows() -> list[dict[str, str]]:
    """The tag -> field mapping as plain rows (docs and API)."""
    return [{"tag": s.tag, "name": s.name, "status": "Mandatory" if s.status == "M" else "Optional",
             "fields": ", ".join(s.fields), "used_for": s.used_for} for s in MT700_TAGS]
