"""F. UCP 600 / ISBP 745 checks added from the bank's "Initial UCP and ISBP Validation Rules" list.

Pack-level checks (complete presentation, examination deadline) are reported on the LC application, the reference
document of the pack; the others on the document they concern.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import timedelta
from decimal import Decimal

from te_domain.documents import DocType
from te_domain.normalize import normalize_text

from te_rules.verification.framework import (
    PackContext,
    Sev,
    VDoc,
    VResult,
    ev,
    fail,
    manual,
    na,
    ok,
    raw,
    sentence,
    val,
    vrule,
    warn,
)
from te_rules.verification.rules.common import (
    CREDIT,
    SHIPMENT,
    contains,
    issuing_bank_name,
    lc_text,
    same_party,
    same_place,
    shipment_date,
    tolerance_pct,
)
from te_rules.verification.rules.credit import (
    add_banking_days,
    country,
    credit_origin,
    credit_quantity,
    invoice_quantity,
    is_banking_day,
    looks_copy,
    origin_in_text,
    partial_shipments_prohibited,
    presented_for,
    quantity_tolerance,
    required_docs,
    required_for,
    same_country,
    subject,
)

CAT_PRES = "Presentation"
CAT_DOCS = "Shipment documents vs credit"
CAT_CONS = "Consistency across documents"
NO_LC = "No credit in this pack - upload the MT700 (or the LC application) to enable this check."
INV, BL, AWB = DocType.COMMERCIAL_INVOICE, DocType.BILL_OF_LADING, DocType.AIR_WAYBILL
LABEL = {DocType.COMMERCIAL_INVOICE: "commercial invoice", DocType.BILL_OF_LADING: "bill of lading",
         DocType.AIR_WAYBILL: "air waybill", DocType.INSURANCE_DOCUMENT: "insurance document",
         DocType.CERTIFICATE_OF_ORIGIN: "certificate of origin", DocType.PACKING_LIST: "packing list",
         DocType.WEIGHT_LIST: "weight list", DocType.INSPECTION_CERTIFICATE: "inspection certificate",
         DocType.BENEFICIARY_CERTIFICATE: "beneficiary certificate",
         DocType.DRAFT_BILL_OF_EXCHANGE: "draft / bill of exchange"}


# ---------------------------------------------------------------- presentation (pack level)
@vrule("VR-056", "All stipulated documents presented", category=CAT_PRES, severity=Sev.MAJOR,
       applies_to=CREDIT, refs=["UCP600 14(g)", "UCP600 14(h)", "UCP600 17"],
       description="Every document listed in the credit's 'documents required' must be in the pack, in the number of "
                   "originals and copies asked for (at least one original of each unless the credit accepts "
                   "copies). Documents the credit does not ask for are disregarded, and so are conditions that no "
                   "stipulated document has to evidence.")
def all_presented(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    if ctx.lc_doc is None or d.id != ctx.lc_doc.id:
        return  # checked once, on the reference credit (the MT700 when there is one)
    shipment_docs = ctx.of(*SHIPMENT)
    if not shipment_docs:
        yield na(all_presented, "No shipment documents in this pack yet - nothing has been presented.")
        return
    items = required_docs(ctx)
    if not items:
        yield manual(all_presented, "The credit's list of required documents could not be read: check the "
                                    "presentation against field 46A by hand.", ev(d, "documents_required"))
        return
    missing = [r for r in items if r.doc_type is not None and not presented_for(ctx, r)]
    unknown = [r for r in items if r.doc_type is None]
    wanted = {r.doc_type for r in items}
    extra = [x for x in shipment_docs if x.doc_type not in wanted]
    if missing:
        yield fail(all_presented, "Not presented: " + "; ".join(r.label for r in missing) + ".",
                   ev(d, "documents_required"))
    else:
        yield ok(all_presented, f"All {len(items) - len(unknown)} stipulated document(s) are in the pack.",
                 ev(d, "documents_required"))
    for r in unknown:
        yield manual(all_presented, f"Could not match {r.label} to a document type - confirm it was presented.")
    if extra:
        names = ", ".join(sorted({LABEL.get(x.doc_type, x.doc_type.value) for x in extra}))
        yield warn(all_presented, f"Not asked for by the credit: {names}. These are disregarded and may be returned "
                                  "to the presenter (UCP 600 14(g)).", severity=Sev.INFO)
    counts = [f"{LABEL.get(r.doc_type, 'item ' + str(r.no)) if r.doc_type else 'item ' + str(r.no)}"
              + (f" ({subject(r.text).lower()})" if sum(x.doc_type == r.doc_type for x in items) > 1 and subject(r.text)
                 else "") + f": {r.counts}"
              for r in items if r.doc_type is not None and presented_for(ctx, r)]
    if counts:
        yield manual(all_presented, "Confirm the number of originals and copies presented - " + "; ".join(counts)
                     + ".")


@vrule("VR-057", "Original or copy as the credit requires", category=CAT_PRES, severity=Sev.CRITICAL,
       applies_to=SHIPMENT, refs=["UCP600 17", "ISBP745 A6"],
       description="At least one original of each stipulated document must be presented unless the credit asks only "
                   "for copies. A copy transport document that the credit asks for is examined against the credit's "
                   "terms and for conflicting data, not under the original-document rules of UCP 600 Arts. 19-25.")
def original_or_copy(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    item = required_for(ctx, d.doc_type, d)
    if not looks_copy(d):
        yield ok(original_or_copy, "No copy marking found; presented as an original.")
        return
    if item is None:
        yield na(original_or_copy, "Marked as a copy; the credit does not list this document (see VR-056).")
    elif item.copies_only:
        extra = " Examined for conflicting data, not under UCP 600 Arts. 19-25 (ISBP 745 A6)." \
            if d.doc_type in (BL, AWB) else ""
        yield ok(original_or_copy, f"Marked as a copy, which the credit accepts ({item.label}).{extra}")
    else:
        yield fail(original_or_copy, f"Only a copy was presented; the credit requires {item.counts} ({item.label}).")


@vrule("VR-059", "Examination deadline (5 banking days)", category=CAT_PRES, severity=Sev.MINOR,
       refs=["UCP600 14(b)", "UCP600 16(c)", "UCP600 16(d)", "UCP600 16(f)"],
       description="The bank has at most five banking days following the day of presentation to examine and decide. "
                   "A refusal must be one notice that states the refusal, every discrepancy and what is done with the "
                   "documents, sent by the close of the fifth banking day; asking the applicant for a waiver does not "
                   "extend this. Weekends are skipped; public holidays must be checked by the examiner.")
def exam_deadline(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    anchor = ctx.lc_doc or ctx.first(INV) or (ctx.of(*SHIPMENT) or [None])[0]
    if anchor is None or d.id != anchor.id:
        return  # reported once per pack
    if not ctx.of(*SHIPMENT):
        yield na(exam_deadline, "No shipment documents yet - no presentation to examine.")
        return
    if ctx.presented_on is None:
        yield na(exam_deadline, "Date of receipt of the documents not known.")
        return
    deadline = add_banking_days(ctx.presented_on, 5)
    left = sum(1 for i in range(1, (deadline - ctx.today).days + 1)
               if is_banking_day(ctx.today + timedelta(days=i)))
    base = (f"Presented (received) {ctx.presented_on:%d-%b-%Y}; examination and any refusal notice due by close of "
            f"business {deadline:%d-%b-%Y}.")
    if ctx.today > deadline:
        yield warn(exam_deadline, base + " That date has passed: the bank can no longer claim the documents do not "
                                         "comply (UCP 600 16(f)).")
    else:
        yield manual(exam_deadline, base + f" {left} banking day(s) left. A refusal must be a single notice listing "
                                           "every discrepancy and the disposition of the documents (UCP 600 16(c)); "
                                           "seeking the applicant's waiver does not extend the deadline.")


# ---------------------------------------------------------------- consistency (UCP 600 14(d), ISBP 745 L7)
@vrule("VR-064", "Ports and origin do not conflict", category=CAT_CONS, severity=Sev.MAJOR,
       applies_to=(INV, DocType.PACKING_LIST, BL, DocType.INSPECTION_CERTIFICATE, DocType.WEIGHT_LIST,
                   DocType.BENEFICIARY_CERTIFICATE),
       refs=["UCP600 14(d)", "ISBP745 L7"],
       description="Ports and country of origin shown on a document must not conflict with the credit. Data is read "
                   "in context: different wording alone is not a conflict. Where the credit states an origin, every "
                   "document that mentions origin must agree with it, even if no certificate of origin is required.")
def ports_origin(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc = ctx.lc_doc
    if lc is None:
        yield na(ports_origin, NO_LC)
        return
    issues, checked = [], []
    if d.doc_type != BL:  # B/L ports are checked by VR-045
        for f in ("port_of_loading", "port_of_discharge"):
            if raw(d, f) and raw(lc, f):
                checked.append(f.replace("_", " "))
                if not same_place(raw(lc, f), raw(d, f)):
                    issues.append((f"{f.replace('_', ' ')} '{raw(d, f)}' vs credit '{raw(lc, f)}'", f))
    want = credit_origin(ctx)
    got = raw(d, "country_of_origin") or origin_in_text(d.text)
    if want and got:
        checked.append("origin")
        if not same_country(want, got):
            issues.append((f"origin '{got.title()}', credit states {country(want).title()}", "country_of_origin"))
    if issues:
        yield fail(ports_origin, sentence("; ".join(i[0] for i in issues)) + ".", ev(d, issues[0][1]),
                   ev(lc, issues[0][1]))
    elif checked:
        yield ok(ports_origin, "No conflict with the credit: " + ", ".join(checked) + ".")
    else:
        yield na(ports_origin, "No ports or origin shown to compare.")


# ---------------------------------------------------------------- invoice (ISBP 745 C1, UCP 600 Art. 30-32)
# A title line on its own ("PROFORMA INVOICE"), not a reference such as "Proforma invoice RH/PI/2026/041 dated ...".
_NOT_COMMERCIAL = re.compile(r"^\s*(PRO[- ]?FORMA|PROVISIONAL|DRAFT)\s+(COMMERCIAL\s+)?INVOICE\s*$", re.I | re.M)


@vrule("VR-065", "Invoice is not pro forma or provisional", category=CAT_DOCS, severity=Sev.CRITICAL,
       applies_to=[INV], refs=["UCP600 18", "ISBP745 C1"],
       description="A credit calling for an invoice is met by any type of invoice (commercial, customs, tax, final, "
                   "consular ...) and a document titled 'Invoice' also meets a call for a commercial invoice, but a "
                   "provisional or pro forma invoice is never acceptable unless the credit allows it.")
def invoice_title(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    title = raw(d, "title") or ""
    m = _NOT_COMMERCIAL.search(title) or _NOT_COMMERCIAL.search(d.text or "")
    allowed = re.search(r"PRO[- ]?FORMA INVOICES? (?:IS |ARE )?ACCEPTABLE|PROVISIONAL INVOICES? (?:IS |ARE )?"
                        r"ACCEPTABLE", lc_text(ctx).upper())
    if m and not allowed:
        yield fail(invoice_title, f"Titled '{m.group(0).strip()}': a pro forma or provisional invoice does not meet "
                                  "the credit's invoice requirement.", ev(d, "title"))
    else:
        yield ok(invoice_title, f"Titled '{title or 'invoice'}' - an acceptable invoice type.", ev(d, "title"))


@vrule("VR-068", "Quantity within the allowed tolerance", category=CAT_DOCS, severity=Sev.MAJOR, applies_to=[INV],
       refs=["UCP600 30(a)", "UCP600 30(b)"],
       description="'About' or 'approximately' allows 10% more or less on the amount, quantity or unit price it "
                   "qualifies. Otherwise a bulk quantity may vary by 5% (if the amount is not exceeded), but a "
                   "quantity stated in packing units or individual items has no tolerance. There is no blanket 5%.")
def qty_tolerance(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    q = credit_quantity(ctx)
    got = invoice_quantity(d, q.unit if q else None)
    if ctx.lc_doc is None:
        yield na(qty_tolerance, NO_LC)
        return
    if q is None or got is None:
        yield na(qty_tolerance, "No quantity stated in the credit's goods description, or none on the invoice.")
        return
    pct, why = quantity_tolerance(ctx, q)
    hi = q.qty * (Decimal(100) + pct) / Decimal(100)
    total, amount = val(d, "total_amount"), val(ctx.lc_doc, "amount")
    over_amount = (total is not None and amount is not None
                   and total > amount * (Decimal(100) + tolerance_pct(ctx)) / Decimal(100))
    if got > hi:
        yield fail(qty_tolerance, f"Invoice quantity {got:,} exceeds the credit's {q.raw.lower()} "
                                  f"(max {hi:,.2f}; {why}).", ev(d, "total_quantity"), ev(ctx.lc_doc,
                                                                                           "goods_description"))
    elif got > q.qty and pct == 5 and over_amount:
        yield fail(qty_tolerance, "The 5% quantity tolerance applies only if the drawing does not exceed the credit "
                                  "amount, and it does.", ev(d, "total_amount"))
    else:
        yield ok(qty_tolerance, f"Invoice quantity {got:,} vs credit {q.raw.lower()} - within tolerance ({why}).",
                 ev(d, "total_quantity"))


@vrule("VR-069", "Partial and instalment shipments", category=CAT_DOCS, severity=Sev.MAJOR, applies_to=[INV],
       refs=["UCP600 30(c)", "UCP600 31", "UCP600 32"],
       description="Partial drawings or shipments are allowed unless the credit prohibits them. If prohibited, the "
                   "full quantity must be shipped (the amount may be up to 5% less) and all transport documents must "
                   "show the same vessel and journey. If the credit sets instalments and one is missed, the credit "
                   "ceases for that and every later instalment.")
def partials(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc = ctx.lc_doc
    if lc is None:
        yield na(partials, NO_LC)
        return
    req = lc_text(ctx).upper()
    if re.search(r"\bINSTAL+MENTS?\b|SHIPMENT SCHEDULE|(?:MONTHLY|WEEKLY|QUARTERLY) SHIPMENTS?", req):
        yield manual(partials, "The credit sets instalments: confirm this drawing/shipment falls in its period and "
                               "no earlier instalment was missed - a missed instalment ends availability for it and "
                               "all later ones (UCP 600 32).")
    if not partial_shipments_prohibited(ctx):
        yield ok(partials, "Partial shipments / drawings are allowed (the credit does not prohibit them, UCP 600 "
                           "31(a)).", ev(lc, "partial_shipments"))
        return
    issues = []
    q = credit_quantity(ctx)
    got = invoice_quantity(d, q.unit if q else None)
    if q is not None and got is not None:
        pct, _ = quantity_tolerance(ctx, q)
        if got < q.qty * (Decimal(100) - pct) / Decimal(100):
            issues.append(f"invoice covers {got:,} of the {q.raw.lower()} ordered")
    total, amount = val(d, "total_amount"), val(lc, "amount")
    if total is not None and amount is not None and total < amount * Decimal("0.95") - tolerance_pct(ctx) * amount \
            / Decimal(100):
        issues.append(f"drawing {total:,.2f} is more than 5% below the credit amount {amount:,.2f}")
    journeys = {(normalize_text(raw(t, "vessel_name") or "")[:20], val(t, "on_board_date"),
                 normalize_text(raw(t, "port_of_loading") or "")[:15]) for t in ctx.of(BL)}
    if len(journeys) > 1:
        issues.append(f"{len(journeys)} bills of lading show different vessels, dates or ports (partial shipment, "
                      "UCP 600 31(b))")
    if issues:
        yield fail(partials, "Partial shipments are prohibited but " + "; ".join(issues) + ".", ev(d, "total_amount"),
                   ev(lc, "partial_shipments"))
    else:
        yield ok(partials, "Partial shipments prohibited: full quantity and amount presented on one journey.",
                 ev(lc, "partial_shipments"))


# ---------------------------------------------------------------- air waybill (UCP 600 Art. 23)
@vrule("VR-066", "Air waybill as required", category=CAT_DOCS, severity=Sev.CRITICAL, applies_to=[AWB],
       refs=["UCP600 23(a)", "ISBP745 A6"],
       description="An air transport document must name the carrier, be signed by the carrier or a named agent, show "
                   "the airports of departure and destination stated in the credit, and be the original for the "
                   "consignor or shipper.")
def awb_terms(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    item = required_for(ctx, AWB)
    if item is None:
        yield na(awb_terms, "The credit does not call for an air waybill (see VR-048 / VR-056).")
        return
    if looks_copy(d) and item.copies_only:
        yield na(awb_terms, "Copy air waybill: examined for conflicting data only (ISBP 745 A6).")
        return
    up = (d.text or "").upper()
    lc = ctx.lc_doc
    issues, good = [], []
    (good if raw(d, "carrier_name") or "CARRIER" in up else issues).append("carrier named")
    (good if re.search(r"\bAS (THE )?CARRIER|AGENT (FOR|ON BEHALF OF)|CARRIER'?S? SIGNATURE|SIGNATURE OF ISSUING "
                       r"CARRIER", up) else issues).append("signed for the carrier")
    for f, lf in (("airport_of_departure", "port_of_loading"), ("airport_of_destination", "port_of_discharge")):
        if raw(d, f) and raw(lc, lf):
            (good if same_place(raw(lc, lf), raw(d, f)) else issues).append(
                f"{f.replace('_', ' ')} {raw(d, f)} (credit: {raw(lc, lf)})")
    if re.search(r"ORIGINAL\s*(?:3|THREE)?\s*\(?\s*FOR (?:THE )?(?:CONSIGNOR|SHIPPER)", up):
        good.append("original for consignor/shipper")
    else:
        yield manual(awb_terms, "Confirm this is the 'original for consignor/shipper'.")
    if issues:
        yield fail(awb_terms, "Not as required: " + "; ".join(issues) + ".", ev(d, "airport_of_destination"))
    else:
        yield ok(awb_terms, sentence(", ".join(good)) + ".", ev(d, "carrier_name"))


# ---------------------------------------------------------------- insurance (UCP 600 Art. 28)
@vrule("VR-067", "Insurance issuer, form and route", category=CAT_DOCS, severity=Sev.CRITICAL,
       applies_to=[DocType.INSURANCE_DOCUMENT],
       refs=["UCP600 28(a)", "UCP600 28(b)", "UCP600 28(c)", "UCP600 28(f)(iii)"],
       description="Issued and signed by an insurance company, underwriter or their agent; cover notes are not "
                   "accepted; if issued in more than one original, all must be presented; cover at least from the "
                   "place of shipment to the place of discharge stated in the credit (from the place of taking in "
                   "charge to the final destination when the credit names them in 44A / 44B).")
def ins_form(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    up = (d.text or "").upper()
    lc = ctx.lc_doc
    issues, good = [], []
    if re.search(r"\bCOVER\s*NOTE\b", (raw(d, "title") or "") + "\n" + up[:800], re.I):
        issues.append("a cover note, which is not accepted (UCP 600 28(c))")
    who = (raw(d, "issuer_name") or "") + " " + up[:600]
    if re.search(r"INSURANCE|ASSURANCE|UNDERWRITER|LLOYD|INSURER|TAKAFUL", who.upper()):
        good.append("issued by an insurer")
    else:
        yield manual(ins_form, "Confirm the document is issued and signed by an insurance company, underwriter or "
                               "their agent / proxy (UCP 600 28(a)).", ev(d, "issuer_name"))
    if lc is not None:
        # 28(f)(iii): from the place of taking in charge or shipment to the place of discharge or final destination
        # stated in the credit: 44A / 44B when the credit names them (the inland legs must be covered), else 44E / 44F
        for f, inland, port in (("voyage_from", "place_of_receipt", "port_of_loading"),
                                ("voyage_to", "place_of_delivery", "port_of_discharge")):
            want = raw(lc, inland) or raw(lc, port)
            if raw(d, f) and want:
                if same_place(want, raw(d, f)) or contains(raw(d, f), want):
                    good.append(f"cover {f.split('_')[1]} {raw(d, f)}")
                else:
                    tag = (" (field 44A)" if f == "voyage_from" else " (field 44B)") if raw(lc, inland) else ""
                    issues.append(f"cover {f.split('_')[1]} '{raw(d, f)}', credit route '{want}'{tag}")
    n = val(d, "originals_issued")
    if n and n > 1:
        yield manual(ins_form, f"Issued in {n} originals: confirm all {n} are presented (UCP 600 28(b)).",
                     ev(d, "originals_issued"))
    if issues:
        yield fail(ins_form, "Insurance document is " + "; ".join(issues) + ".", ev(d, "voyage_to"), ev(d, "title"))
    else:
        yield ok(ins_form, sentence(", ".join(good)) + "." if good else "No issues found.", ev(d, "voyage_from"))


# ---------------------------------------------------------------- certificates (ISBP 745 A12, L5-L7)
_DATED_BEFORE = re.compile(r"DATED (?:ON OR )?(?:BEFORE|PRIOR TO|NOT LATER THAN|NO LATER THAN|LATEST ON) (?:THE )?"
                           r"(?:DATE OF (?:THE )?)?(?:SHIPMENT|LOADING|BILLS? OF LADING|B/L|TRANSPORT DOCUMENT|"
                           r"AIR ?WAYBILL|AWB|ON[- ]BOARD)")
_EVENT_BEFORE = re.compile(r"(?:BEFORE|PRIOR TO) (?:THE )?(?:DATE OF )?(?:SHIPMENT|LOADING)|PRE-?SHIPMENT")
_EVENT_EVIDENCE = re.compile(r"PRE-?SHIPMENT|(?:BEFORE|PRIOR TO) (?:THE )?(?:SHIPMENT|LOADING)|AT THE TIME OF "
                             r"(?:SHIPMENT|LOADING)|DURING LOADING")


@vrule("VR-071", "Pre-shipment event evidenced", category=CAT_DOCS, severity=Sev.MAJOR,
       applies_to=(DocType.INSPECTION_CERTIFICATE, DocType.BENEFICIARY_CERTIFICATE, DocType.CERTIFICATE_OF_ORIGIN,
                   DocType.WEIGHT_LIST),
       refs=["ISBP745 A12", "UCP600 14(d)"],
       description="A certificate may be issued after shipment. But if the credit requires it to evidence an event "
                   "before shipment (e.g. inspection before shipment), its title, content or date must show the event "
                   "took place on or before the shipment date; if the credit says 'dated before shipment', its date "
                   "must be.")
def pre_shipment(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    item = required_for(ctx, d.doc_type, d)
    if item is None:
        yield na(pre_shipment, "The credit does not list this certificate.")
        return
    dated, event = _DATED_BEFORE.search(item.text), _EVENT_BEFORE.search(item.text)
    if not (dated or event):
        yield na(pre_shipment, "The credit does not require a pre-shipment event for this certificate.")
        return
    shipped, tdoc = shipment_date(ctx)
    issued = val(d, "issue_date")
    if shipped is None or issued is None:
        yield na(pre_shipment, "Shipment date or certificate date not available.")
        return
    evid = (ev(d, "issue_date"), ev(tdoc, "on_board_date") if tdoc is not None else None)
    if issued <= shipped:
        yield ok(pre_shipment, f"Dated {issued:%d-%b-%Y}, on or before shipment {shipped:%d-%b-%Y}.", *evid)
    elif dated:
        yield fail(pre_shipment, f"The credit requires it dated no later than shipment; dated {issued:%d-%b-%Y}, after "
                                 f"shipment {shipped:%d-%b-%Y}.", *evid)
    elif _EVENT_EVIDENCE.search((raw(d, "title") or "") + "\n" + (d.text or "").upper()):
        yield ok(pre_shipment, f"Issued after shipment ({issued:%d-%b-%Y}) but states the event took place before "
                               "shipment (ISBP 745 A12).", *evid)
    else:
        yield fail(pre_shipment, f"Issued {issued:%d-%b-%Y}, after shipment {shipped:%d-%b-%Y}, and nothing in its "
                                 "title or content shows the event took place before shipment.", *evid)


@vrule("VR-072", "Certificate of origin parties", category=CAT_DOCS, severity=Sev.MAJOR,
       applies_to=[DocType.CERTIFICATE_OF_ORIGIN], refs=["ISBP745 L5", "ISBP745 L6"],
       description="A consignee shown on the certificate of origin must not conflict with the consignee on the "
                   "transport document. If the transport document is made out 'to order' or to a bank, the "
                   "certificate may show the applicant or another party named in the credit, but not the "
                   "beneficiary. The exporter or consignor may be someone other than the beneficiary.")
def co_parties(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc, tdoc = ctx.lc_doc, ctx.first(BL, AWB)
    cons, tcons = raw(d, "consignee"), raw(tdoc, "consignee")
    ben = raw(lc, "beneficiary_name") if lc else raw(ctx.first(INV), "seller_name")
    named = [x for x in (raw(lc, "applicant_name"), issuing_bank_name(ctx), raw(tdoc, "notify_party")) if x]
    exp = raw(d, "exporter")
    note = f" Exporter '{exp}' differs from the beneficiary, which is acceptable (ISBP 745 L6)." \
        if exp and ben and not same_party(exp, ben) else ""
    if not cons or not tcons:
        yield na(co_parties, "Consignee not shown on the certificate or on the transport document." + note)
        return
    to_order = bool(re.search(r"\bTO ORDER\b|\bBANK\b", tcons.upper())) or any(
        contains(tcons, b) for b in [issuing_bank_name(ctx)] if b)
    if to_order:
        if ben and same_party(cons, ben):
            yield fail(co_parties, f"Consignee is the beneficiary '{cons}'; with a transport document made out "
                                   f"'{tcons}', it may be the applicant or another party named in the credit, not the "
                                   "beneficiary.", ev(d, "consignee"), ev(tdoc, "consignee"))
        elif any(same_party(cons.split(",")[0], n.split(",")[0]) for n in named):
            yield ok(co_parties, f"Consignee '{cons}' is a party named in the credit; transport document is made out "
                                 f"'{tcons}'." + note, ev(d, "consignee"))
        else:
            yield warn(co_parties, f"Consignee '{cons}' is not a party named in the credit (transport document made "
                                   f"out '{tcons}'). Check it does not conflict." + note, ev(d, "consignee"),
                       severity=Sev.MINOR)
    elif same_party(cons.split(",")[0], tcons.split(",")[0]):
        yield ok(co_parties, f"Consignee '{cons}' matches the transport document." + note, ev(d, "consignee"))
    else:
        yield fail(co_parties, f"Consignee '{cons}' conflicts with the transport document's consignee '{tcons}'.",
                   ev(d, "consignee"), ev(tdoc, "consignee"))

