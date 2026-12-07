"""C. Pre-issuance & applicant KYC: LC application, proforma, trade licence, import permit, board resolution."""
from __future__ import annotations

import re
from collections.abc import Iterator

from te_domain.documents import DocType
from te_domain.normalize import detect_incoterm, normalize_text
from te_domain.swift_mt700 import spec_for

from te_rules.verification.framework import PackContext, Sev, VDoc, VResult, ev, fail, manual, na, ok, raw, val, vrule, warn
from te_rules.verification.rules.common import (
    CREDIT,
    contains,
    issuing_bank_name,
    lc_text,
    norm_ref,
    same_party,
    same_place,
)

CAT_LC = "LC terms"
CAT_KYC = "Applicant KYC & authority"
NO_LC = "No credit in this pack - upload the MT700 (or the LC application) to enable this check."


def _names(text: str | None) -> list[str]:
    """'Ahmed Al Farsi (Manager) and Fatima Al Farsi, Partner' -> ['AHMED AL FARSI', 'FATIMA AL FARSI']"""
    if not text:
        return []
    t = re.sub(r"\((.*?)\)", " ", text)
    parts = re.split(r",|;|\n|\band\b|&|/", t, flags=re.I)
    roles = r"\b(MR|MRS|MS|MISS|DR|MANAGER|PARTNER|OWNER|DIRECTOR|AUTHORI[SZ]ED|SIGNATORY|NAME|ACTING|JOINTLY|" \
            r"SEVERALLY|CEO|CFO|CHAIRMAN|SECRETARY|\d+ PERCENT|\d+%)\b"
    out = []
    for p in parts:
        n = re.sub(r"\s+", " ", re.sub(roles, " ", normalize_text(p))).strip()
        if len(n.split()) >= 2:
            out.append(n)
    return list(dict.fromkeys(out))


# ---------------------------------------------------------------- issued credit (SWIFT MT700)
_MT700_MANDATORY = ("27", "40A", "20", "31C", "40E", "31D", "50", "59", "32B", "41a", "49")
_BY = ("BY PAYMENT", "BY ACCEPTANCE", "BY NEGOTIATION", "BY DEF PAYMENT", "BY MIXED PYMT")


@vrule("VR-018", "MT700 complete and well-formed", category=CAT_LC, severity=Sev.MAJOR,
       applies_to=[DocType.DOCUMENTARY_CREDIT], refs=["SWIFT MT700 network rules", "UCP600 1"],
       description="The issued credit is the source of truth, so the message must be complete: every mandatory "
                   "field present (27, 40A, 20, 31C, 40E, 31D, 50, 59, 32B, 41a, 49), in the SWIFT format, and "
                   "following the network rules (44C or 44D, not both; drafts 42C and drawee 42a together, or 42M "
                   "alone, or 42P alone). Rules other than UCP (e.g. ISP98) are flagged, because this rulebook "
                   "applies UCP 600.")
def mt700_wellformed(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    tags = list(getattr(d.model, "swift_tags", []))
    have = {s.tag for t in tags if (s := spec_for(t)) is not None}
    issues = [f"mandatory field {t} missing" for t in _MT700_MANDATORY if t not in have]
    issues += list(getattr(d.model, "swift_warnings", []))
    if {"44C", "44D"} <= have:
        issues.append("both 44C (latest shipment date) and 44D (shipment period) present - only one is allowed")
    pay = {t for t in ("42C", "42a", "42M", "42P") if t in have}
    if pay and pay not in ({"42C", "42a"}, {"42M"}, {"42P"}):
        issues.append(f"payment fields {', '.join(sorted(pay))}: allowed are 42C with 42a, or 42M alone, or 42P alone")
    by = (raw(d, "available_by") or "").upper()
    if by and not by.startswith(_BY):
        issues.append(f"41a '{by}' is not one of {', '.join(_BY)}")
    rules_ = (raw(d, "applicable_rules") or "").upper()
    notes = []
    if rules_ and "UCP" not in rules_:
        notes.append(f"applicable rules are '{rules_}', not UCP - this rulebook applies UCP 600")
    form = (raw(d, "form_of_credit") or "").upper()
    if form and not form.startswith("IRREVOCABLE"):
        issues.append(f"40A form of credit '{form}' is not IRREVOCABLE")
    seq = raw(d, "sequence_of_total") or ""
    if (m := re.match(r"\s*(\d)/(\d)", seq)) and m.group(2) != "1":
        notes.append(f"27 says {seq}: the credit continues in MT701 messages - include every part in the same file")
    if issues:
        yield fail(mt700_wellformed, "MT700: " + "; ".join(issues) + ".", ev(d, "document_number"))
    else:
        yield ok(mt700_wellformed, f"All {len(_MT700_MANDATORY)} mandatory fields present; {len(tags)} fields read "
                                   f"({', '.join(tags)}).", ev(d, "document_number"))
    for n in notes:
        yield warn(mt700_wellformed, n[:1].upper() + n[1:] + ".", ev(d, "applicable_rules"), severity=Sev.MINOR)
    yield manual(mt700_wellformed, "Confirm this MT700 is the credit in the bank's trade system, as sent/received "
                                   "over SWIFT, and that every MT707 amendment accepted by the beneficiary is "
                                   "reflected (amendments are not read yet).")


@vrule("VR-021", "Credit issued as applied for", category=CAT_LC, severity=Sev.MAJOR,
       applies_to=[DocType.LC_APPLICATION],
       description="When the issued credit (MT700) is in the pack it is the reference for every check. The "
                   "application must agree with it: amount, currency, parties, dates, ports, trade term, partial "
                   "shipments, transhipment, presentation period and insurance cover. A difference means the credit "
                   "was issued or amended on other terms - confirm it was agreed with the applicant.")
def issued_as_applied(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    mt = ctx.first(DocType.DOCUMENTARY_CREDIT)
    if mt is None:
        yield na(issued_as_applied, "No MT700 in this pack: the application is the reference for the credit terms.")
        return
    diffs: list[tuple[str, str]] = []

    def cmp_val(f: str, label: str) -> None:
        a, b = val(d, f), val(mt, f)
        if a is not None and b is not None and a != b:
            diffs.append((f"{label}: application {raw(d, f)}, MT700 {raw(mt, f)}", f))

    def cmp(f: str, label: str, same: object) -> None:
        a, b = raw(d, f), raw(mt, f)
        if a and b and not same(a, b):  # type: ignore[operator]
            diffs.append((f"{label}: application '{a}', MT700 '{b}'", f))

    for f, label in (("currency", "currency"), ("amount", "amount"), ("expiry_date", "expiry"),
                     ("latest_shipment_date", "latest shipment"), ("presentation_period_days", "presentation days"),
                     ("insurance_coverage_pct", "insurance %")):
        cmp_val(f, label)
    cmp("applicant_name", "applicant", same_party)
    cmp("beneficiary_name", "beneficiary", same_party)
    cmp("port_of_loading", "port of loading", same_place)
    cmp("port_of_discharge", "port of discharge", same_place)
    cmp("incoterm", "trade term", lambda a, b: normalize_text(a)[:3] == normalize_text(b)[:3])
    for f, label in (("partial_shipments", "partial shipments"), ("transhipment", "transhipment")):
        cmp(f, label, lambda a, b: ("NOT" in a.upper()) == ("NOT" in b.upper()))
    if raw(d, "lc_number_reference") and raw(mt, "lc_number_reference"):
        cmp("lc_number_reference", "credit number", lambda a, b: norm_ref(b) in norm_ref(a) or norm_ref(a) in
            norm_ref(b))
    if diffs:
        yield warn(issued_as_applied, "The issued credit differs from the application - " + "; ".join(x[0] for x in
                   diffs) + ". All documents are checked against the MT700.", ev(d, diffs[0][1]),
                   ev(mt, diffs[0][1]))
    else:
        yield ok(issued_as_applied, "The MT700 matches the application on amount, parties, dates, ports and terms.",
                 ev(mt, "amount"))


# ---------------------------------------------------------------- LC application
@vrule("VR-020", "LC dates are coherent", category=CAT_LC, severity=Sev.MAJOR, applies_to=CREDIT,
       refs=["UCP600 6(d)", "UCP600 14(c)"],
       description="Latest shipment date must fall after the application date and on or before the expiry date, "
                   "leaving time to present documents.")
def lc_dates(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    app, ship, exp = val(d, "issue_date"), val(d, "latest_shipment_date"), val(d, "expiry_date")
    if not (ship and exp):
        yield na(lc_dates, "Latest shipment or expiry date missing.")
        return
    if ship > exp:
        yield fail(lc_dates, f"Latest shipment {ship:%d-%b-%Y} is after expiry {exp:%d-%b-%Y}.",
                   ev(d, "latest_shipment_date"), ev(d, "expiry_date"))
    elif app and ship <= app:
        yield fail(lc_dates, f"Latest shipment {ship:%d-%b-%Y} is not after the application date.",
                   ev(d, "latest_shipment_date"), ev(d, "issue_date"))
    else:
        period = val(d, "presentation_period_days") or 21
        gap = (exp - ship).days
        msg = f"Shipment by {ship:%d-%b-%Y}, expiry {exp:%d-%b-%Y} ({gap} days later)."
        if gap < period:
            yield warn(lc_dates, msg + f" Less than the {period}-day presentation period: late shipments leave "
                                       "little time to present.", ev(d, "expiry_date"), severity=Sev.MINOR)
        else:
            yield ok(lc_dates, msg, ev(d, "latest_shipment_date"), ev(d, "expiry_date"))


@vrule("VR-022", "Insurance cover requirement adequate", category=CAT_LC, severity=Sev.MAJOR,
       applies_to=CREDIT, refs=["UCP600 28(f)(ii)"],
       description="Under CIF/CIP terms the credit should call for insurance of at least 110% of the value.")
def lc_insurance(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    term = (val(d, "incoterm") or detect_incoterm(d.text)[0] or "").upper()
    if term not in ("CIF", "CIP"):
        yield na(lc_insurance, f"Trade term {term or 'unknown'}: insurance is the buyer's responsibility.")
        return
    pct = val(d, "insurance_coverage_pct")
    if pct is None:
        m = re.search(r"(\d{3})\s*(PERCENT|PCT|%)", lc_text(ctx).upper())
        pct = int(m.group(1)) if m else None
    if pct is None:
        yield fail(lc_insurance, f"{term} credit but no insurance requirement found in the documents required.")
    elif pct < 110:
        yield fail(lc_insurance, f"Insurance required for {pct}% only; at least 110% expected.",
                   ev(d, "insurance_coverage_pct"))
    else:
        yield ok(lc_insurance, f"{term} credit requires insurance for {pct}% of value.", ev(d, "documents_required"))


# ---------------------------------------------------------------- proforma
@vrule("VR-023", "Proforma amount = LC amount", category=CAT_LC, severity=Sev.CRITICAL,
       applies_to=[DocType.PROFORMA_INVOICE],
       description="The credit amount applied for must match the proforma invoice it is based on.")
def proforma_amount(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc = ctx.lc_doc
    if lc is None:
        yield na(proforma_amount, NO_LC)
        return
    a, b = val(d, "total_amount"), val(lc, "amount")
    ca, cb = val(d, "currency"), val(lc, "currency")
    if a is None or b is None:
        yield na(proforma_amount, "Amounts not available.")
    elif ca and cb and ca != cb:
        yield fail(proforma_amount, f"Proforma in {ca}, credit in {cb}.", ev(d, "currency"), ev(lc, "currency"))
    elif a != b:
        yield fail(proforma_amount, f"Proforma total {a:,.2f} differs from LC amount {b:,.2f}.",
                   ev(d, "total_amount"), ev(lc, "amount"))
    else:
        yield ok(proforma_amount, f"Proforma total {ca or ''} {a:,.2f} = LC amount.", ev(d, "total_amount"),
                 ev(lc, "amount"))


@vrule("VR-024", "Proforma parties and terms = LC", category=CAT_LC, severity=Sev.MAJOR,
       applies_to=[DocType.PROFORMA_INVOICE],
       description="Buyer/seller, trade term and ports on the proforma must match the LC application.")
def proforma_terms(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc = ctx.lc_doc
    if lc is None:
        yield na(proforma_terms, NO_LC)
        return
    checks = [("buyer_name", "applicant_name", same_party, "Buyer vs applicant"),
              ("seller_name", "beneficiary_name", same_party, "Seller vs beneficiary"),
              ("port_of_loading", "port_of_loading", lambda a, b: same_place(b, a), "Port of loading"),
              ("port_of_discharge", "port_of_discharge", lambda a, b: same_place(b, a), "Port of discharge"),
              ("incoterm", "incoterm", lambda a, b: normalize_text(a) == normalize_text(b), "Trade term")]
    bad = []
    for f_doc, f_lc, same, label in checks:
        a, b = raw(d, f_doc), raw(lc, f_lc)
        if a and b and not same(a, b):
            bad.append((label, a, b, f_doc))
    if bad:
        label, a, b, f = bad[0]
        yield fail(proforma_terms, "; ".join(f"{lbl}: proforma '{x}' vs LC '{y}'" for lbl, x, y, _ in bad),
                   ev(d, f), ev(lc, f))
    else:
        yield ok(proforma_terms, "Buyer, seller, ports and trade term agree with the LC application.",
                 ev(d, "buyer_name"), ev(d, "seller_name"))


@vrule("VR-025", "Proforma referenced and valid when LC applied", category=CAT_LC, severity=Sev.MINOR,
       applies_to=[DocType.PROFORMA_INVOICE],
       description="The LC application should reference this proforma, and the proforma should still be valid on "
                   "the application date.")
def proforma_ref(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc = ctx.lc_doc
    if lc is None:
        yield na(proforma_ref, NO_LC)
        return
    num = raw(d, "document_number")
    if num and norm_ref(num) not in norm_ref(lc.text):
        yield warn(proforma_ref, f"LC application does not reference proforma {num}.", ev(d, "document_number"))
        return
    until, applied = val(d, "valid_until"), val(lc, "issue_date")
    if until and applied and applied > until:
        yield warn(proforma_ref, f"Proforma expired {until:%d-%b-%Y}, before the LC application "
                                 f"({applied:%d-%b-%Y}).", ev(d, "valid_until"), ev(lc, "issue_date"))
    else:
        yield ok(proforma_ref, f"Proforma {num or ''} is referenced by the LC application and valid on that date.",
                 ev(d, "document_number"))


# ---------------------------------------------------------------- trade licence
@vrule("VR-026", "Licence holder = LC applicant", category=CAT_KYC, severity=Sev.CRITICAL,
       applies_to=[DocType.TRADE_LICENCE], description="The trade licence must belong to the LC applicant.")
def licence_holder(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc = ctx.lc_doc
    if lc is None:
        yield na(licence_holder, NO_LC)
        return
    a, b = raw(d, "trade_name"), raw(lc, "applicant_name")
    if a and b and not same_party(a, b):
        yield fail(licence_holder, f"Licence is for '{a}', applicant is '{b}'.", ev(d, "trade_name"),
                   ev(lc, "applicant_name"))
    elif a and b:
        yield ok(licence_holder, f"Licence holder '{a}' is the applicant.", ev(d, "trade_name"))
    else:
        yield na(licence_holder, "Names not available.")


@vrule("VR-027", "Trade licence valid for the life of the credit", category=CAT_KYC, severity=Sev.MAJOR,
       applies_to=[DocType.TRADE_LICENCE],
       description="The licence must be valid on the LC application date and should not expire before the credit.")
def licence_valid(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    exp, issued = val(d, "expiry_date"), val(d, "issue_date")
    lc = ctx.lc_doc
    applied, lc_exp = (val(lc, "issue_date"), val(lc, "expiry_date")) if lc else (ctx.today, None)
    applied = applied or ctx.today
    if exp is None:
        yield na(licence_valid, "Licence expiry date not available.")
    elif exp < applied or (issued and issued > applied):
        yield fail(licence_valid, f"Licence not valid on {applied:%d-%b-%Y} (valid "
                                  f"{issued:%d-%b-%Y} to {exp:%d-%b-%Y})." if issued else
                   f"Licence expired {exp:%d-%b-%Y}.", ev(d, "expiry_date"))
    elif lc_exp and exp < lc_exp:
        yield warn(licence_valid, f"Licence expires {exp:%d-%b-%Y}, before the credit ({lc_exp:%d-%b-%Y}); "
                                  "obtain the renewed licence.", ev(d, "expiry_date"), severity=Sev.MINOR)
    else:
        yield ok(licence_valid, f"Licence valid until {exp:%d-%b-%Y}.", ev(d, "expiry_date"))


@vrule("VR-028", "Licensed activity covers the goods", category=CAT_KYC, severity=Sev.MINOR,
       applies_to=[DocType.TRADE_LICENCE],
       description="The applicant's licensed business activities should cover the goods being imported.")
def licence_activity(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    acts = normalize_text(raw(d, "business_activities"))
    goods_doc = ctx.first(DocType.PROFORMA_INVOICE, DocType.COMMERCIAL_INVOICE, DocType.LC_APPLICATION)
    goods = normalize_text(raw(goods_doc, "goods_description") or " ".join(
        li.description.raw or "" for li in getattr(goods_doc.model, "line_items", [])) if goods_doc else "")
    if not acts or not goods:
        yield na(licence_activity, "Activities or goods description not available.")
        return
    stems = {w[:6] for w in goods.split() if len(w) > 4}
    hits = sorted({w for w in acts.split() if len(w) > 4 and w[:6] in stems})
    if hits:
        yield ok(licence_activity, f"Licensed activities mention: {', '.join(hits[:5]).lower()}.",
                 ev(d, "business_activities"))
    else:
        yield manual(licence_activity, "Could not match the goods to the licensed activities - confirm the "
                                       "applicant is licensed to trade these goods.", ev(d, "business_activities"))


# ---------------------------------------------------------------- import permit
@vrule("VR-029", "Import permit parties, origin and port match", category=CAT_KYC, severity=Sev.MAJOR,
       applies_to=[DocType.IMPORT_PERMIT],
       description="Importer = applicant, supplier = beneficiary, origin and port of entry as in the LC.")
def permit_parties(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc = ctx.lc_doc
    if lc is None:
        yield na(permit_parties, NO_LC)
        return
    bad = []
    pairs = [("importer_name", "applicant_name", same_party), ("supplier_name", "beneficiary_name", same_party),
             ("port_of_entry", "port_of_discharge", lambda a, b: same_place(a, b) or same_place(b, a)),
             ("country_of_origin", "country_of_origin", lambda a, b: contains(a, b) or contains(b, a))]
    for fd, fl, same in pairs:
        a, b = raw(d, fd), raw(lc, fl)
        if fl == "country_of_origin" and not b:
            m = re.search(r"COUNTRY OF ORIGIN:?\s*([A-Z][A-Za-z ]+?)[.\n]", lc.text or "", re.I)
            b = m.group(1) if m else None
        if a and b and not same(a, b):
            bad.append(f"{fd.replace('_', ' ')} '{a}' vs '{b}'")
    if bad:
        yield fail(permit_parties, "Permit does not match the deal: " + "; ".join(bad) + ".", ev(d, "importer_name"))
    else:
        yield ok(permit_parties, "Importer, supplier, origin and port of entry match the LC.", ev(d, "importer_name"),
                 ev(d, "port_of_entry"))


@vrule("VR-030", "Import permit value covers the credit", category=CAT_KYC, severity=Sev.MAJOR,
       applies_to=[DocType.IMPORT_PERMIT], description="The permit's maximum value must cover the LC amount.")
def permit_value(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc = ctx.lc_doc
    mx, amt = val(d, "max_value"), val(lc, "amount") if lc else None
    if mx is None or amt is None:
        yield na(permit_value, "Permit value or LC amount not available.")
    elif val(d, "currency") and val(lc, "currency") and val(d, "currency") != val(lc, "currency"):
        yield manual(permit_value, f"Permit in {val(d, 'currency')}, LC in {val(lc, 'currency')} - convert and "
                                   "compare.", ev(d, "max_value"))
    elif mx < amt:
        yield fail(permit_value, f"Permit covers {mx:,.2f} only; LC is {amt:,.2f}.", ev(d, "max_value"),
                   ev(lc, "amount"))
    else:
        yield ok(permit_value, f"Permit covers up to {mx:,.2f} (LC {amt:,.2f}).", ev(d, "max_value"))


@vrule("VR-031", "Import permit valid for the shipment", category=CAT_KYC, severity=Sev.MAJOR,
       applies_to=[DocType.IMPORT_PERMIT],
       description="The permit must be valid when the LC is applied for and still valid at the latest shipment "
                   "date (goods arrive after shipment).")
def permit_validity(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc = ctx.lc_doc
    until = val(d, "valid_until")
    start = val(d, "valid_from") or val(d, "issue_date")
    ship = val(lc, "latest_shipment_date") if lc else None
    applied = val(lc, "issue_date") if lc else None
    if until is None:
        yield na(permit_validity, "Permit validity not available.")
    elif ship and until < ship:
        yield fail(permit_validity, f"Permit expires {until:%d-%b-%Y}, before the latest shipment "
                                    f"date {ship:%d-%b-%Y}.", ev(d, "valid_until"), ev(lc, "latest_shipment_date"))
    elif applied and start and start > applied:
        yield warn(permit_validity, f"Permit only valid from {start:%d-%b-%Y}, after the LC application.",
                   ev(d, "valid_from"))
    else:
        yield ok(permit_validity, f"Permit valid until {until:%d-%b-%Y}.", ev(d, "valid_until"))


@vrule("VR-032", "Import permit covers the HS codes", category=CAT_KYC, severity=Sev.MAJOR,
       applies_to=[DocType.IMPORT_PERMIT],
       description="Every HS code on the invoice/proforma must be covered by the import permit.")
def permit_hs(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    permitted = set(re.findall(r"\d{4}\.?\d{2}", (raw(d, "hs_codes") or "") + " " + (d.text or "")))
    inv = ctx.first(DocType.COMMERCIAL_INVOICE, DocType.PROFORMA_INVOICE)
    codes = {li.hs_code.raw.strip() for li in getattr(inv.model, "line_items", []) if li.hs_code.raw} if inv else set()
    if not codes and inv is not None:
        codes = set(re.findall(r"\b\d{4}\.\d{2}\b", inv.text))
    if not permitted or not codes:
        yield na(permit_hs, "HS codes not available on the permit or the invoice.")
        return
    norm = {c.replace(".", "") for c in permitted}
    missing = sorted(c for c in codes if c.replace(".", "") not in norm)
    if missing:
        yield fail(permit_hs, f"HS code(s) {', '.join(missing)} not covered by the permit.", ev(d, "hs_codes"))
    else:
        yield ok(permit_hs, f"HS codes {', '.join(sorted(codes))} are covered.", ev(d, "hs_codes"))


# ---------------------------------------------------------------- board resolution & signatories
@vrule("VR-033", "Board resolution authorises this credit", category=CAT_KYC, severity=Sev.CRITICAL,
       applies_to=[DocType.BOARD_RESOLUTION],
       description="The resolution must pre-date the application, name the issuing bank and beneficiary, and "
                   "authorise at least the LC amount.")
def resolution_scope(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc = ctx.lc_doc
    if lc is None:
        yield na(resolution_scope, NO_LC)
        return
    issues = []
    rd, ad = val(d, "issue_date"), val(lc, "issue_date")
    if rd and ad and rd > ad:
        issues.append(f"passed {rd:%d-%b-%Y}, after the application {ad:%d-%b-%Y}")
    mx, amt = val(d, "max_amount"), val(lc, "amount")
    if mx is not None and amt is not None and mx < amt:
        issues.append(f"authorises {mx:,.2f} only, LC is {amt:,.2f}")
    for fd, fl, label in (("bank_name", "issuing_bank", "bank"), ("beneficiary_name", "beneficiary_name",
                                                                  "beneficiary")):
        a, b = raw(d, fd), (issuing_bank_name(ctx) if fl == "issuing_bank" else raw(lc, fl))
        if a and b and not same_party(a, b):
            issues.append(f"{label} '{a}' vs '{b}'")
    if issues:
        yield fail(resolution_scope, "Resolution does not cover this credit: " + "; ".join(issues) + ".",
                   ev(d, "max_amount"), ev(lc, "amount"))
    elif mx is None:
        yield manual(resolution_scope, "No amount limit extracted - confirm the resolution covers the LC amount.",
                     ev(d, "max_amount"))
    else:
        yield ok(resolution_scope, f"Authorises up to {mx:,.2f} with this bank and beneficiary, passed before the "
                                   "application.", ev(d, "max_amount"))


@vrule("VR-034", "Signatories are authorised", category=CAT_KYC, severity=Sev.CRITICAL,
       applies_to=[DocType.LC_APPLICATION, DocType.BOARD_RESOLUTION],
       description="Whoever signed the LC application must be authorised by the board resolution (and sign jointly "
                   "if required); authorised persons should be owners/managers on the trade licence.")
def signatories(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    res, lic, lc = ctx.first(DocType.BOARD_RESOLUTION), ctx.first(DocType.TRADE_LICENCE), ctx.lc_doc
    if d.doc_type == DocType.LC_APPLICATION:
        signers = _names(raw(d, "signatories") or raw(d, "signatory_name"))
        authorised = _names(raw(res, "authorised_signatories")) if res else []
        if not res:
            yield na(signatories, "No board resolution in this pack.")
        elif not signers or not authorised:
            yield manual(signatories, "Signatory names not extracted - compare manually.", ev(d, "signatories"))
        else:
            unauth = [s for s in signers if not any(same_party(s, a) for a in authorised)]
            jointly = "JOINT" in (raw(res, "signing_rule") or res.text or "").upper()
            missing = [a for a in authorised if not any(same_party(a, s) for s in signers)] if jointly else []
            if unauth or missing:
                msg = []
                if unauth:
                    msg.append(f"not authorised: {', '.join(unauth).title()}")
                if missing:
                    msg.append(f"must sign jointly, missing: {', '.join(missing).title()}")
                yield fail(signatories, "Application signatories - " + "; ".join(msg) + ".", ev(d, "signatories"),
                           ev(res, "authorised_signatories"))
            else:
                yield ok(signatories, f"Signed by {', '.join(signers).title()}, authorised by the resolution"
                                      f"{' (jointly)' if jointly else ''}.", ev(d, "signatories"))
    else:  # board resolution vs trade licence owners
        authorised = _names(raw(d, "authorised_signatories"))
        owners = _names(raw(lic, "owners")) if lic else []
        if not lic:
            yield na(signatories, "No trade licence in this pack.")
        elif not authorised or not owners:
            yield manual(signatories, "Names not extracted - compare resolution with licence owners manually.")
        else:
            outsiders = [a for a in authorised if not any(same_party(a, o) for o in owners)]
            if outsiders:
                yield warn(signatories, f"Authorised person(s) not listed as owner/manager on the trade licence: "
                                        f"{', '.join(outsiders).title()}.", ev(d, "authorised_signatories"),
                           ev(lic, "owners"))
            else:
                yield ok(signatories, f"Authorised signatories are owners/managers per the trade licence "
                                      f"({', '.join(authorised).title()}).", ev(d, "authorised_signatories"))
    _ = lc


@vrule("VR-035", "Trade licence number consistent", category=CAT_KYC, severity=Sev.MAJOR,
       applies_to=[DocType.IMPORT_PERMIT, DocType.BOARD_RESOLUTION],
       description="Documents quoting the applicant's trade licence must quote the same number as the licence.")
def licence_number(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lic = ctx.first(DocType.TRADE_LICENCE)
    want = raw(lic, "document_number")
    got = raw(d, "trade_licence_reference")
    if not want:
        yield na(licence_number, "No trade licence number available in this pack.")
    elif norm_ref(want) in norm_ref(got or d.text):
        yield ok(licence_number, f"Quotes trade licence {want}.", ev(d, "trade_licence_reference"))
    elif got:
        yield fail(licence_number, f"Quotes licence '{got}', the licence document is {want}.",
                   ev(d, "trade_licence_reference"), ev(lic, "document_number"))
    else:
        yield warn(licence_number, f"Trade licence {want} not quoted.", severity=Sev.MINOR)
