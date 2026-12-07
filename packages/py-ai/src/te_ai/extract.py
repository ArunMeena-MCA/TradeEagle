"""Document extraction: LLM reads values *as printed* with line citations; code normalises and grounds them.

Flow: build a JSON schema from the te_domain model -> gateway (prompt ``extract.document``) -> for each field:
normalise raw text in code -> ground against OCR lines -> combine confidences -> ``Evidenced`` value.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from te_domain.common import Evidenced
from te_domain.documents import BaseDoc, DocType, LineItem, field_kinds, model_for
from te_domain.layout import LayoutDocument
from te_domain.normalize import parse_amount, parse_count, parse_currency, parse_date

from te_ai.grounding import ground
from te_ai.llm.gateway import LLMGateway

FIELD_HELP: dict[str, str] = {
    "document_number": "the document's own number (invoice no., B/L no., policy no., certificate no.)",
    "issue_date": "date of issue of the document",
    "issuer_name": "name of the party that issued/signed the document",
    "lc_number_reference": "documentary credit / L/C number if quoted on the document",
    "signed": "evidence of signature or authentication (signature, stamp with signature, 'digitally signed')",
    "title": "the document title exactly as printed (e.g. 'COMMERCIAL INVOICE')",
    "goods_description": "full description of the goods as printed (all lines of the goods description)",
    "seller_name": "seller / exporter / beneficiary name", "seller_address": "seller address",
    "buyer_name": "buyer / importer / applicant name", "buyer_address": "buyer address",
    "currency": "currency of the invoice amount (code or symbol as printed)",
    "total_amount": "the final total amount payable as printed (not a subtotal)",
    "incoterm": "trade term as printed, e.g. 'CIF'", "incoterm_place": "named place of the trade term",
    "country_of_origin": "country of origin of goods",
    "port_of_loading": "port of loading", "port_of_discharge": "port of discharge",
    "total_quantity": "total quantity of goods", "quantity_unit": "unit of the total quantity (KGS, PCS, MT...)",
    "carrier_name": "name of the carrier as identified on the B/L",
    "signatory_capacity": "capacity of the signatory as printed: carrier, master, or agent for/on behalf of ...",
    "shipper": "shipper", "consignee": "consignee (e.g. 'TO ORDER OF XYZ BANK')", "notify_party": "notify party",
    "vessel_name": "ocean vessel name", "voyage_number": "voyage number",
    "place_of_receipt": "place of receipt / taking in charge", "place_of_delivery": "place of delivery",
    "on_board_date": "date in the on-board notation (or issue date of a 'shipped on board' B/L)",
    "on_board_notation": "the on-board notation text", "clauses": "any clause about defective goods/packaging",
    "freight": "freight payment notation (PREPAID / COLLECT) as printed",
    "originals_issued": "number of originals issued as printed (e.g. 'THREE (3)')",
    "transhipment_indicated": "evidence that transhipment will or may take place",
    "gross_weight": "gross weight", "net_weight": "net weight", "weight_unit": "weight unit",
    "container_numbers": "container number(s)", "number_of_packages": "number of packages",
    "insured_party": "insured / assured party", "insured_amount": "amount insured",
    "risks_covered": "risks / clauses covered", "claims_payable_at": "place where claims are payable",
    "cover_effective_date": "date from which cover is effective (if different from issue date)",
    "voyage_from": "voyage from", "voyage_to": "voyage to",
    "exporter": "exporter", "tenor": "tenor of the draft (AT SIGHT / xx DAYS AFTER ...)",
    "drawee": "drawee of the draft", "drawer": "drawer of the draft",
    "amount": "the main amount of the document (LC amount on an LC application, sum of a draft)",
    "signatory_name": "name(s) of the person(s) who signed, as printed under the signature",
    "amount_in_words": "the amount written in words, exactly as printed",
    "hs_code": "HS / tariff code", "hs_codes": "all HS codes printed, comma separated",
    "proforma_reference": "proforma invoice number referenced", "import_permit_reference": "import permit number",
    "bl_reference": "bill of lading number referenced on this document",
    "invoice_reference": "commercial invoice number referenced on this document",
    "container_number": "container number(s)", "measurement_cbm": "total measurement / volume in CBM",
    "place_of_issue": "place where the document was issued",
    # LC application
    "applicant_name": "applicant (buyer) name", "beneficiary_name": "beneficiary (seller) name",
    "issuing_bank": "bank asked to issue the credit", "advising_bank": "advising bank",
    "tolerance": "amount tolerance as printed (e.g. 'None', '+/-5%')", "available_by": "available by (payment type)",
    "expiry_date": "expiry date", "expiry_place": "place of expiry",
    "latest_shipment_date": "latest date of shipment", "presentation_period_days": "presentation period in days",
    "partial_shipments": "partial shipments allowed / not allowed, as printed",
    "transhipment": "transhipment allowed / not allowed, as printed",
    "insurance_coverage_pct": "insurance cover percentage required (e.g. 110)",
    "documents_required": "full text of the documents-required list",
    "additional_conditions": "full text of the additional conditions",
    "signatories": "names of the applicant's signatories",
    # KYC documents
    "importer_name": "importer name", "supplier_name": "supplier / exporter name",
    "valid_from": "validity start date", "valid_until": "validity end date",
    "max_value": "maximum value covered", "port_of_entry": "port of entry",
    "trade_licence_reference": "trade licence number referenced", "trade_name": "registered trade name",
    "legal_form": "legal form of the company", "business_activities": "licensed business activities",
    "owners": "owners / partners / managers names with roles and shares",
    "company_name": "company passing the resolution", "bank_name": "bank named in the resolution",
    "max_amount": "maximum amount authorised", "authorised_signatories": "names of the authorised signatories",
    "signing_rule": "how signatories must sign (jointly / severally / singly)",
    # transport / other
    "airport_of_departure": "airport of departure", "airport_of_destination": "airport of destination",
    "flight_number": "flight number", "flight_date": "flight date",
    "country_of_destination": "country of destination", "requested_by": "party that requested the inspection",
    "place_of_inspection": "place of inspection", "conclusion": "inspection result / conclusion",
    "payee": "party to whose order the draft is payable", "place_of_drawing": "place where the draft was drawn",
}

_VALUE = {
    "type": "object", "additionalProperties": False, "required": ["raw", "lines", "confidence"],
    "properties": {"raw": {"type": ["string", "null"]}, "lines": {"type": "array", "items": {"type": "string"}},
                   "confidence": {"type": "number"}},
}
_LINE_ITEM_FIELDS = ["description", "hs_code", "quantity", "unit", "unit_price", "amount"]


def build_schema(model: type[BaseDoc]) -> dict[str, Any]:
    names = list(field_kinds(model))
    fields = {"type": "object", "additionalProperties": False, "required": names,
              "properties": {n: _VALUE for n in names}}
    props: dict[str, Any] = {"fields": fields}
    required = ["fields"]
    if "line_items" in model.model_fields:
        props["line_items"] = {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": _LINE_ITEM_FIELDS,
            "properties": {n: _VALUE for n in _LINE_ITEM_FIELDS}}}
        required.append("line_items")
    return {"type": "object", "additionalProperties": False, "required": required, "properties": props}


def field_guide(model: type[BaseDoc]) -> str:
    rows = [f"- {n} ({k}): {FIELD_HELP.get(n, n.replace('_', ' '))}" for n, k in field_kinds(model).items()]
    if "line_items" in model.model_fields:
        rows.append("- line_items: one entry per goods line with description, quantity, unit, unit_price, amount")
    return "\n".join(rows)


def normalise(kind: str, raw: str | None, name: str = "") -> Any:
    if raw is None:
        return None
    if kind == "decimal":
        return parse_amount(raw)
    if kind == "date":
        return parse_date(raw)
    if kind == "int":
        return parse_count(raw)
    if kind == "bool":
        return bool(raw.strip())
    if name == "currency":
        return parse_currency(raw) or raw.strip().upper()
    return raw.strip()


@dataclass
class ExtractionResult:
    document: BaseDoc
    call_id: Any
    cost_usd: float


def _evidenced(kind: str, name: str, item: dict[str, Any], layout: LayoutDocument,
               page_range: tuple[int, int]) -> Evidenced[Any]:
    raw = item.get("raw")
    if kind == "bool" and not raw:
        return Evidenced(raw=None, value=False, confidence=float(item.get("confidence") or 0.5))
    g = ground(raw, list(item.get("lines") or []), layout, page_range=page_range)
    model_conf = float(item.get("confidence") or 0.0)
    value = normalise(kind, raw, name)
    conf = round(min(model_conf, 1.0) * (g.score if raw else 1.0), 3)
    note = g.note
    if raw and value is None and kind in ("decimal", "date", "int"):
        note, conf = f"could not normalise '{raw}' as {kind}", min(conf, 0.3)
    return Evidenced(raw=raw, value=value, line_keys=g.line_keys, page_no=g.page_no, bbox=g.bbox,
                     confidence=conf, grounding_score=g.score, note=note)


async def extract_document(gateway: LLMGateway, doc_type: DocType, layout: LayoutDocument, page_from: int,
                           page_to: int, *, redaction_level: str = "pii", transaction_id: Any = None
                           ) -> ExtractionResult:
    model = model_for(doc_type)
    schema = build_schema(model)
    res = await gateway.run("extract.document", {
        "doc_type": doc_type.value, "field_guide": field_guide(model), "page_from": str(page_from),
        "page_to": str(page_to), "document_text": layout.render_for_llm(page_from, page_to),
    }, redaction_level=redaction_level, schema_override=schema, transaction_id=transaction_id)
    kinds = field_kinds(model)
    values: dict[str, Any] = {}
    for name, kind in kinds.items():
        item = res.data.get("fields", {}).get(name) or {}
        values[name] = _evidenced(kind, name, item, layout, (page_from, page_to))
    if "line_items" in model.model_fields:
        items = []
        for li in res.data.get("line_items") or []:
            items.append(LineItem(**{
                n: _evidenced("decimal" if n in ("quantity", "unit_price", "amount") else "str", n, li.get(n) or {},
                              layout, (page_from, page_to)) for n in _LINE_ITEM_FIELDS}))
        values["line_items"] = items
    doc = model(doc_type=doc_type, **values)
    return ExtractionResult(document=doc, call_id=res.call_id, cost_usd=res.cost_usd)


def flatten_fields(doc: BaseDoc) -> list[tuple[str, Evidenced[Any]]]:
    """[(field_path, Evidenced)] for persistence; line items become ``line_items[0].amount`` etc."""
    out: list[tuple[str, Evidenced[Any]]] = []
    for name in type(doc).model_fields:
        v = getattr(doc, name)
        if isinstance(v, Evidenced):
            out.append((name, v))
        elif name == "line_items":
            for i, li in enumerate(v):
                out.extend((f"line_items[{i}].{n}", getattr(li, n)) for n in _LINE_ITEM_FIELDS)
    return out


def jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value
