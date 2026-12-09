"""A. Authenticity & integrity - applies to every document."""
from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import timedelta

from te_domain.common import Evidenced
from te_domain.documents import DocType

from te_rules.verification.framework import PackContext, Sev, VDoc, VResult, ev, fail, manual, na, ok, raw, vrule, warn
from te_rules.verification.rules.common import ALL_KNOWN, SHIPMENT, norm_ref, same_document, signature_evidence
from te_rules.verification.rules.credit import required_for

CAT = "Authenticity & integrity"

REQUIRED_FIELDS: dict[DocType, list[str]] = {
    DocType.DOCUMENTARY_CREDIT: ["document_number", "issue_date", "applicant_name", "beneficiary_name", "currency",
                                 "amount", "expiry_date", "available_by"],
    DocType.LC_APPLICATION: ["document_number", "issue_date", "applicant_name", "beneficiary_name", "currency",
                             "amount", "expiry_date", "latest_shipment_date"],
    DocType.PROFORMA_INVOICE: ["document_number", "issue_date", "seller_name", "buyer_name", "currency",
                               "total_amount"],
    DocType.IMPORT_PERMIT: ["document_number", "issue_date", "importer_name", "valid_until"],
    DocType.TRADE_LICENCE: ["document_number", "trade_name", "expiry_date"],
    DocType.BOARD_RESOLUTION: ["company_name", "issue_date", "authorised_signatories"],
    DocType.COMMERCIAL_INVOICE: ["document_number", "issue_date", "seller_name", "buyer_name", "currency",
                                 "total_amount"],
    DocType.PACKING_LIST: ["number_of_packages", "gross_weight"],
    DocType.BILL_OF_LADING: ["document_number", "shipper", "consignee", "port_of_loading", "port_of_discharge",
                             "vessel_name", "on_board_date"],
    DocType.AIR_WAYBILL: ["document_number", "issue_date", "airport_of_departure", "airport_of_destination"],
    DocType.INSURANCE_DOCUMENT: ["document_number", "issue_date", "currency", "insured_amount", "risks_covered"],
    DocType.CERTIFICATE_OF_ORIGIN: ["document_number", "issue_date", "country_of_origin", "issuer_name"],
    DocType.INSPECTION_CERTIFICATE: ["document_number", "issue_date", "issuer_name", "conclusion"],
    DocType.DRAFT_BILL_OF_EXCHANGE: ["issue_date", "currency", "amount", "drawee", "tenor"],
}

# A "non-negotiable copy" is not listed here: a copy is acceptable when the credit asks for one (ISBP 745 A6) and is
# judged against the credit's original/copy requirement by VR-057.
_SPECIMEN = re.compile(r"\b(SPECIMEN|SAMPLE (?:DOCUMENT|ONLY|COPY|FORM)|SAMPLE\W+NOT VALID|FOR TRAINING|"
                       r"NOT (?:A )?VALID (?:DOCUMENT|FOR (?:PRESENTATION|NEGOTIATION|USE))|NOT A VALID|VOID|"
                       r"CANCELL?ED|DRAFT (BILL OF LADING|B/?L|COPY)|PRO[- ]?FORMA ONLY)\b", re.I)

# Must always be signed: transport (UCP 600 19-25), insurance (28(a)), drafts, and any certificate, declaration or
# statement (ISBP 745 A3-A5). Invoices (UCP 600 18(a)(iv)), packing and weight lists only when the credit says so.
_SIGNATURE_IF_REQUIRED = (DocType.COMMERCIAL_INVOICE, DocType.PACKING_LIST, DocType.WEIGHT_LIST)


@vrule("VR-001", "Document type recognised", category=CAT, severity=Sev.MAJOR,
       description="The document must be recognised as a known trade/KYC document type with good confidence, "
                   "otherwise no type-specific checks can be applied.")
def type_recognised(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    if d.doc_type == DocType.OTHER:
        yield warn(type_recognised, "Document type not recognised (e.g. index, covering letter). No type-specific "
                                    "checks applied - confirm it is not a required document.")
    elif d.doc_type_confidence < 0.7:
        yield warn(type_recognised, f"Recognised as {d.doc_type.value} with low confidence "
                                    f"({d.doc_type_confidence:.0%}); confirm the type.", severity=Sev.MINOR)
    else:
        yield ok(type_recognised, f"Recognised as {d.doc_type.value.replace('_', ' ')} "
                                  f"({d.doc_type_confidence:.0%}).", ev(d, "title"))


@vrule("VR-002", "No specimen / void / draft marking", category=CAT, severity=Sev.MAJOR,
       refs=["ISBP821 A27"],
       description="Text such as SPECIMEN, SAMPLE, VOID, NOT A VALID DOCUMENT or DRAFT B/L means the document is not "
                   "an operative original.")
def specimen_mark(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    if not (d.text or "").strip():
        yield manual(specimen_mark, "No text could be read from this page, so a SPECIMEN / VOID / DRAFT marking "
                                    "could not be checked - inspect the image.")
        return
    m = _SPECIMEN.search(d.text or "")
    if not m:
        yield ok(specimen_mark, "No specimen, void or draft marking found.")
    elif ctx.training_mode:
        yield warn(specimen_mark, f"Marked '{m.group(0)}' - accepted only because training mode is on.",
                   severity=Sev.INFO)
    else:
        yield fail(specimen_mark, f"Document is marked '{m.group(0)}': it is not an operative original.")


@vrule("VR-003", "File not modified after creation", category=CAT, severity=Sev.MAJOR,
       description="A PDF saved again after creation (incremental update) or with a modification date later than "
                   "its creation date may have been edited. Digitally signed PDFs also add updates - check manually.")
def pdf_edits(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    if d.pdf_incremental_updates > 0:
        yield warn(pdf_edits, f"The PDF was saved {d.pdf_incremental_updates} more time(s) after it was first "
                              "created (incremental update). Compare with the original from the issuer.")
    elif d.pdf_created and d.pdf_modified and d.pdf_modified[:8] > d.pdf_created[:8]:
        yield warn(pdf_edits, f"PDF modification date ({d.pdf_modified[:8]}) is later than its creation date "
                              f"({d.pdf_created[:8]}).", severity=Sev.MINOR)
    else:
        yield ok(pdf_edits, "No sign of editing after the file was created.")


@vrule("VR-004", "Readable source (text layer or good OCR)", category=CAT, severity=Sev.MINOR,
       description="Digitally generated PDFs are read exactly; scanned pages rely on OCR. Low OCR confidence means "
                   "values must be compared with the image.")
def readability(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    if d.text_source == "native":
        yield ok(readability, "Digital document - text read directly from the PDF (no OCR errors possible).")
    elif not d.text.strip():
        yield fail(readability, "Scanned page with no OCR text - configure OCR (Azure Document Intelligence).",
                   severity=Sev.MAJOR)
    elif d.ocr_confidence < 0.85:
        yield warn(readability, f"Scanned document with low OCR confidence ({d.ocr_confidence:.0%}); compare key "
                                "values with the image.")
    else:
        yield ok(readability, f"Scanned document, OCR confidence {d.ocr_confidence:.0%}.")


@vrule("VR-005", "Not a re-used / duplicate file", category=CAT, severity=Sev.MAJOR,
       description="The identical file already uploaded in another pack can indicate a duplicate presentation or "
                   "document re-use (a common trade-fraud pattern). The same document presented twice in one pack "
                   "(e.g. a PDF and a scan of one B/L) is reported too: a second copy can be taken as an extra "
                   "original or a second drawing, and it makes cross-document checks compare a document with itself.")
def duplicate(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    twins = [o.filename for o in ctx.docs if same_document(d, o)]
    if d.duplicate_of:
        yield warn(duplicate, "The identical file was already uploaded elsewhere: " + ", ".join(d.duplicate_of[:5]))
    if twins:
        yield warn(duplicate, "The same document is in this pack more than once (also: " + ", ".join(twins[:5])
                   + "). Present each document once; it is compared only with the other documents.")
    if not d.duplicate_of and not twins:
        yield ok(duplicate, "File has not been seen in any other pack and is not repeated in this pack.")


@vrule("VR-006", "Signed / authenticated", category=CAT, severity=Sev.MAJOR, applies_to=ALL_KNOWN,
       refs=["UCP600 3", "UCP600 18(a)(iv)", "ISBP745 A3-A5", "ISBP821 A35"],
       description="Transport and insurance documents, drafts and every certificate, declaration or statement must "
                   "be signed. A commercial invoice, packing list or weight list needs a signature only when the "
                   "credit asks for a signed one. The authenticity of the signature always needs a manual comparison.")
def signed(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    if d.doc_type == DocType.DOCUMENTARY_CREDIT:
        yield ok(signed, "SWIFT MT700: authenticated by the SWIFT network, not signed on paper.", ev(d, "title"))
        return
    state, evidence = signature_evidence(d)
    if state == "signed":
        yield ok(signed, f"Signature / authentication present: {evidence}.", ev(d, "signatory_name"), ev(d, "signed"))
        yield manual(signed, "Compare the signature/stamp with the specimen on file or confirm with the issuer.")
        return
    item = required_for(ctx, d.doc_type, d)
    if d.doc_type in _SIGNATURE_IF_REQUIRED and not (item and item.signed):
        yield na(signed, "Not signed, and the credit does not ask for a signed document, so no signature is needed "
                         "(UCP 600 18(a)(iv)).")
    elif state == "block":
        yield manual(signed, f"Only a printed signature block was read ('{evidence}'); the text cannot show whether "
                             "it is actually signed. Check the page image - this document must be signed by its "
                             "issuer.", ev(d, "signed"))
    elif item and item.signed:
        yield fail(signed, f"The credit asks for a signed document ({item.label}); no signature found.")
    else:
        yield fail(signed, "No signature or authentication found; this document must be signed by its issuer.")


@vrule("VR-007", "Mandatory data present", category=CAT, severity=Sev.MAJOR, applies_to=tuple(REQUIRED_FIELDS),
       description="Each document type must show its essential data (number, date, parties, amounts ...).")
def mandatory(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    missing = [f for f in REQUIRED_FIELDS.get(d.doc_type, [])
               if not (isinstance(getattr(d.model, f, None), Evidenced) and getattr(d.model, f).present)]
    if d.doc_type == DocType.COMMERCIAL_INVOICE and not (d.model.goods_description.present  # type: ignore
                                                         or getattr(d.model, "line_items", [])):
        missing.append("goods_description")
    if missing:
        yield fail(mandatory, "Missing: " + ", ".join(m.replace("_", " ") for m in missing) + ".")
    else:
        yield ok(mandatory, f"All {len(REQUIRED_FIELDS.get(d.doc_type, []))} mandatory data items found.")


@vrule("VR-008", "Extraction reliability", category=CAT, severity=Sev.MINOR,
       description="Values the AI could not ground on the page, or read with low confidence, must be checked by a "
                   "person against the document image.")
def reliability(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    read = [n for n, f in d.model if isinstance(f, Evidenced) and f.raw]
    weak = [n for n in read if getattr(d.model, n).confidence < 0.8]
    if not read:
        yield na(reliability, "Nothing was extracted from this document.")
    elif weak:
        yield warn(reliability, "Check these values against the page: " + ", ".join(w.replace("_", " ")
                                                                                     for w in weak[:12]),
                   *[ev(d, n) for n in weak[:6]])
    else:
        yield ok(reliability, "Every extracted value was found on the page with good confidence.")


@vrule("VR-009", "Dates are plausible", category=CAT, severity=Sev.MAJOR,
       description="A document dated in the future, or implausibly old, is a red flag.")
def dates_plausible(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    issue = d.model.issue_date.value
    if issue is None:
        yield na(dates_plausible, "No issue date extracted.")
        return
    if issue > ctx.today + timedelta(days=1):
        if ctx.training_mode:
            yield warn(dates_plausible, f"Dated {issue:%d-%b-%Y}, after today - accepted in training mode "
                                        "(illustrative dates).", ev(d, "issue_date"), severity=Sev.INFO)
        else:
            yield fail(dates_plausible, f"Document is dated {issue:%d-%b-%Y}, which is in the future.",
                       ev(d, "issue_date"))
    elif issue < ctx.today - timedelta(days=3 * 365) and d.doc_type in SHIPMENT:
        yield warn(dates_plausible, f"Shipment document dated {issue:%d-%b-%Y}, more than 3 years ago.",
                   ev(d, "issue_date"))
    else:
        yield ok(dates_plausible, f"Issue date {issue:%d-%b-%Y} is plausible.", ev(d, "issue_date"))


@vrule("VR-010", "Credit number quoted correctly", category=CAT, severity=Sev.CRITICAL, applies_to=SHIPMENT,
       refs=["UCP600 14(d)"],
       description="Shipment documents must quote the documentary credit number of this deal, and it must match.")
def lc_number(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    want = ctx.lc_number
    if not want:
        yield na(lc_number, "No LC number known for this pack (upload the LC application).")
        return
    if norm_ref(want) in norm_ref(d.text):
        yield ok(lc_number, f"Credit number {want} is quoted.", ev(d, "lc_number_reference"))
        return
    got = raw(d, "lc_number_reference")
    if got:
        yield fail(lc_number, f"Document quotes credit number '{got}', not {want}.", ev(d, "lc_number_reference"),
                   ev(ctx.lc_doc, "lc_number_reference"))
    else:
        yield warn(lc_number, f"Credit number {want} is not quoted on this document.", severity=Sev.MINOR)
