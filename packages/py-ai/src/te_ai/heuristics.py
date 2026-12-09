"""Deterministic heuristics used in two places:

1. Cost control: a title-based page classifier that skips the LLM when the page title is unambiguous.
2. Offline mode: ``MockProvider`` uses the label-based extractor so the full pipeline runs without any API key
   (local dev, CI, demos). It is intentionally simple; production quality comes from the LLM route.
"""
from __future__ import annotations

import re
from typing import Any

from te_domain.documents import DocType
from te_domain.layout import LayoutPage
from te_domain.normalize import detect_incoterm

TITLE_PATTERNS: list[tuple[DocType, re.Pattern[str]]] = [
    # order matters: more specific titles first
    (DocType.LC_APPLICATION, re.compile(r"APPLICATION FOR .*(DOCUMENTARY CREDIT|LETTER OF CREDIT)|^(IMPORT )?L/?C "
                                        r"APPLICATION\b", re.I)),
    (DocType.PROFORMA_INVOICE, re.compile(r"^PRO ?-?FORMA INVOICE\b", re.I)),
    (DocType.IMPORT_PERMIT, re.compile(r"^IMPORT (PERMIT|LICEN[CS]E)\b", re.I)),
    (DocType.TRADE_LICENCE, re.compile(r"^(TRADE|COMMERCIAL|BUSINESS) LICEN[CS]E\b", re.I)),
    (DocType.BOARD_RESOLUTION, re.compile(r"RESOLUTION OF THE (BOARD|OWNERS|PARTNERS|DIRECTORS|SHAREHOLDERS)|"
                                          r"^BOARD RESOLUTION\b", re.I)),
    (DocType.DRAFT_BILL_OF_EXCHANGE, re.compile(r"^(DRAFT|BILL OF EXCHANGE)\b", re.I)),
    (DocType.BILL_OF_LADING, re.compile(r"\b(BILL OF LADING|SEA WAYBILL|COMBINED TRANSPORT B/?L)\b", re.I)),
    (DocType.AIR_WAYBILL, re.compile(r"\bAIR ?WAYBILL\b", re.I)),
    (DocType.INSURANCE_DOCUMENT, re.compile(r"\b(INSURANCE (POLICY|CERTIFICATE)|CERTIFICATE OF INSURANCE|MARINE "
                                            r"CARGO POLICY)\b", re.I)),
    (DocType.CERTIFICATE_OF_ORIGIN, re.compile(r"\bCERTIFICATE OF ORIGIN\b", re.I)),
    (DocType.INSPECTION_CERTIFICATE, re.compile(r"INSPECTION CERTIFICATE\b|^(QUALITY|ANALYSIS) CERTIFICATE\b|"
                                                r"^CERTIFICATE OF (INSPECTION|ANALYSIS|QUALITY)\b|"
                                                r"^(MILL |MATERIAL )?TEST CERTIFICATE\b|"
                                                r"^(FUMIGATION|PHYTOSANITARY) CERTIFICATE\b", re.I)),
    (DocType.PACKING_LIST, re.compile(r"^PACKING (AND WEIGHTS? )?LIST\b", re.I)),
    (DocType.WEIGHT_LIST, re.compile(r"^WEIGHT (LIST|CERTIFICATE|NOTE)\b", re.I)),
    (DocType.BENEFICIARY_CERTIFICATE, re.compile(r"^BENEFICIARY'?S? CERTIFICATE\b", re.I)),
    (DocType.COMMERCIAL_INVOICE, re.compile(r"^(COMMERCIAL |TAX |EXPORT )?INVOICE\b", re.I)),
]


def _is_title(text: str) -> bool:
    """Titles are short UPPERCASE lines; title-case table cells (e.g. in a document index) don't count."""
    return 3 < len(text) < 60 and text.isupper()


def classify_title(page: LayoutPage) -> tuple[DocType, float, str | None]:
    """Look at the top lines; return (type, confidence, title_line_key)."""
    top = page.lines[: max(12, len(page.lines) // 4)]
    for ln in top:
        text = ln.text.strip()
        if not _is_title(text):
            continue
        for doc_type, pat in TITLE_PATTERNS:
            if pat.search(text):
                return doc_type, 0.97, ln.key
    return DocType.OTHER, 0.0, None


def classify_text(page_text: str) -> tuple[str, float, bool]:
    up = page_text.upper()
    cont = bool(re.search(r"PAGE\s+[2-9](\s+OF\s+\d)?\b", up))
    lines = [re.sub(r"^\[[^\]]+\]\s*", "", ln) for ln in page_text.splitlines() if not ln.startswith("===")]
    for ln in lines[:20]:
        if not _is_title(ln.strip()):
            continue
        for doc_type, pat in TITLE_PATTERNS:
            if pat.search(ln.strip()):
                return doc_type.value, 0.9, False
    return DocType.OTHER.value, 0.4, cont


_LINE_RE = re.compile(r"^\[(p\d+-l\d+)\]\s?(.*)$")

LABELS: dict[str, list[str]] = {
    "document_number": [r"(?:INVOICE|B/?L|BILL OF LADING|POLICY|CERTIFICATE|DRAFT)\s*(?:NO|NUMBER|#)\.?\s*:?\s*(.*)"],
    "issue_date": [r"^(?:DATE OF ISSUE|ISSUE DATE|INVOICE DATE|DATE)\s*:?\s*(.*)", r"PLACE AND DATE OF ISSUE\s*:?\s*"
                   r"(?:.+?,\s*)?(\d.+)"],
    "lc_number_reference": [r"(?:L/?C|CREDIT|DOCUMENTARY CREDIT)\s*(?:NO|NUMBER)\.?\s*:?\s*([A-Z0-9/-]{5,})"],
    "seller_name": [r"^(?:SELLER|EXPORTER|BENEFICIARY)\s*:?\s*(.*)"],
    "buyer_name": [r"^(?:BUYER|IMPORTER|APPLICANT)\s*:?\s*(.*)"],
    "shipper": [r"^SHIPPER\s*:?\s*(.*)"],
    "exporter": [r"^(?:EXPORTER|CONSIGNOR)\s*:?\s*(.*)"],
    "consignee": [r"^CONSIGNEE\s*:?\s*(.*)"],
    "notify_party": [r"^NOTIFY(?: PARTY)?\s*:?\s*(.*)"],
    "carrier_name": [r"^CARRIER\s*:?\s*(.*)"],
    "vessel_name": [r"(?:OCEAN )?VESSEL\s*(?:NAME)?\s*:?\s*([A-Z][A-Z0-9 .-]+?)(?:\s+VOY.*)?$"],
    "voyage_number": [r"VOY(?:AGE)?\.?\s*(?:NO)?\.?\s*:?\s*([A-Z0-9-]+)"],
    "port_of_loading": [r"PORT OF LOADING\s*:?\s*(.*)"],
    "port_of_discharge": [r"PORT OF DISCHARGE\s*:?\s*(.*)"],
    "place_of_receipt": [r"PLACE OF RECEIPT\s*:?\s*(.*)"],
    "place_of_delivery": [r"PLACE OF DELIVERY\s*:?\s*(.*)"],
    "on_board_date": [r"(?:SHIPPED )?ON BOARD(?: DATE)?\s*:?\s*(?:ON\s*)?(\d.+|[A-Z]{3,9}\.? \d.+)"],
    "on_board_notation": [r"((?:SHIPPED )?ON BOARD.+)"],
    "freight": [r"(FREIGHT (?:PREPAID|COLLECT|PAYABLE AT DESTINATION))"],
    "originals_issued": [r"(?:NO\.?|NUMBER) OF ORIGINALS?(?: B/?L)?(?: ISSUED)?\s*:?\s*(.*)"],
    "signatory_capacity": [r"\bAS (CARRIER|MASTER|AGENT(?: FOR| ON BEHALF OF)?(?: THE)? CARRIER.*)"],
    "signed": [r"((?:AUTHORI[SZ]ED SIGNATORY|SIGNED|SIGNATURE|DIGITALLY SIGNED).*)"],
    "currency": [r"(?:TOTAL|AMOUNT|SUM INSURED|AMOUNT INSURED)[^A-Z0-9]*(?:AMOUNT)?\s*:?\s*([A-Z]{3})\s*[\d]"],
    "total_amount": [r"^(?:GRAND )?TOTAL(?: AMOUNT| VALUE)?\s*:?\s*(?:[A-Z]{3})?\s*([\d.,]+\d)\s*$"],
    "amount": [r"(?:AMOUNT|FOR)\s*:?\s*[A-Z]{3}\s*([\d.,]+\d)"],
    "insured_amount": [r"(?:SUM|AMOUNT) INSURED\s*:?\s*(?:[A-Z]{3})?\s*([\d.,]+\d)"],
    "insured_party": [r"^(?:INSURED|ASSURED)\s*:?\s*(.*)"],
    "risks_covered": [r"((?:INSTITUTE CARGO CLAUSES|ALL RISKS).*)"],
    "claims_payable_at": [r"CLAIMS? (?:ARE )?PAYABLE (?:AT|IN)\s*:?\s*(.*)"],
    "voyage_from": [r"^(?:VOYAGE )?FROM\s*:?\s*(.*)"],
    "voyage_to": [r"^(?:VOYAGE )?TO\s*:?\s*(.*)"],
    "country_of_origin": [r"(?:COUNTRY OF ORIGIN|ORIGIN OF (?:THE )?GOODS)\s*:?\s*(.*)"],
    "gross_weight": [r"GROSS WEIGHT\s*:?\s*([\d.,]+\d)"],
    "net_weight": [r"NET WEIGHT\s*:?\s*([\d.,]+\d)"],
    "weight_unit": [r"(?:GROSS|NET) WEIGHT\s*:?\s*[\d.,]+\s*([A-Z]+)"],
    "number_of_packages": [r"(?:NO\.?|NUMBER) OF (?:PACKAGES|BALES|CARTONS|BAGS)\s*:?\s*([\d.,]+)"],
    "total_quantity": [r"(?:TOTAL )?QUANTITY\s*:?\s*([\d.,]+\d)"],
    "quantity_unit": [r"(?:TOTAL )?QUANTITY\s*:?\s*[\d.,]+\s*([A-Z]+)"],
    "tenor": [r"\bAT\s+(SIGHT|\d+ DAYS.+?)(?:\s+OF THIS|\s+PAY|$)"],
    "drawee": [r"^(?:DRAWEE|TO)\s*:?\s*(.+BANK.*)"],
    "container_numbers": [r"\b([A-Z]{4}\d{7})\b"],
    "issuer_name": [r"^(?:ISSUED BY|ISSUER)\s*:?\s*(.*)"],
    "goods_description": [r"^(?:DESCRIPTION OF GOODS|GOODS DESCRIPTION|DESCRIPTION)\s*:?\s*(.*)"],
}


def _parse_lines(document_text: str) -> list[tuple[str, str]]:
    out = []
    for raw in document_text.splitlines():
        m = _LINE_RE.match(raw)
        if m:
            out.append((m.group(1), m.group(2).strip()))
    return out


def _value(raw: str | None, keys: list[str], conf: float) -> dict[str, Any]:
    return {"raw": raw, "lines": keys if raw else [], "confidence": conf if raw else 0.0}


def heuristic_extract(document_text: str, field_names: list[str], with_line_items: bool) -> dict[str, Any]:
    lines = _parse_lines(document_text)
    fields: dict[str, Any] = {}
    for name in field_names:
        found: tuple[str, list[str]] | None = None
        for pat in LABELS.get(name, []):
            rx = re.compile(pat, re.I)
            for i, (key, text) in enumerate(lines):
                m = rx.search(text)
                if not m:
                    continue
                val = (m.group(1) if m.lastindex else m.group(0)).strip(" :")
                if re.fullmatch(r"\(.*\)|NO\.?|NUMBER", val, re.I):
                    val = ""  # "BENEFICIARY (SELLER)" / "INVOICE NO." -> value is on the next line
                keys = [key]
                if not val and i + 1 < len(lines):  # label on its own line -> value on next line(s)
                    val, keys = lines[i + 1][1], [lines[i + 1][0]]
                    if name == "goods_description":
                        for k2, t2 in lines[i + 2:i + 6]:
                            if re.match(r"^[A-Z ]{3,30}:", t2) or not t2:
                                break
                            val, keys = val + "\n" + t2, [*keys, k2]
                found = (val, keys)
                break
            if found:
                break
        if name == "title" and lines:
            found = next(((t, [k]) for k, t in lines[:6] if any(p.search(t) for _, p in TITLE_PATTERNS)), None)
        if name in ("incoterm", "incoterm_place") and not found:
            for key, text in lines:
                term, place = detect_incoterm(text)
                if term and re.search(rf"\b{term}\b", text.upper()):
                    found = ((term if name == "incoterm" else place) or "", [key])
                    break
            if found and not found[0]:
                found = None
        if name == "seller_name" and not found and lines:
            # invoices usually start with the seller's letterhead
            idx = 1 if any(p.search(lines[0][1]) for _, p in TITLE_PATTERNS) else 0
            found = (lines[idx][1], [lines[idx][0]]) if idx < len(lines) else None
        if name == "transhipment_indicated":
            found = next(((t, [k]) for k, t in lines if re.search(r"TRANS-?SHIP", t, re.I)
                          and not re.search(r"NOT|PROHIBIT", t, re.I)), None)
        fields[name] = _value(found[0] if found else None, found[1] if found else [], 0.85)
    result: dict[str, Any] = {"fields": fields}
    if with_line_items:
        items = []
        rx = re.compile(r"^(.+?)\s+([\d.,]+)\s*(KGS?|PCS|MT|UNITS|NOS|BALES)\s+(?:[A-Z]{3}\s*)?([\d.,]+)\s+"
                        r"(?:[A-Z]{3}\s*)?([\d.,]+\d)$", re.I)
        for key, text in lines:
            m = rx.match(text)
            if m:
                item = {n: _value(m.group(i + 1), [key], 0.8) for i, n in
                        enumerate(["description", "quantity", "unit", "unit_price", "amount"])}
                item["hs_code"] = _value(None, [], 0.0)
                items.append(item)
        result["line_items"] = items
    return result

