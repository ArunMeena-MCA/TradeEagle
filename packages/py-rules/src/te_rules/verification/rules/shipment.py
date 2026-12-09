"""D. Shipment documents against the credit terms (UCP 600 / ISBP 821). Reference = LC application in the pack."""
from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import date, timedelta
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
)
from te_rules.verification.rules.common import (
    CREDIT,
    SHIPMENT,
    contains,
    is_bic,
    issuing_bank_name,
    lc_text,
    norm_ref,
    same_party,
    same_place,
    shipment_date,
    tolerance_pct,
)
from te_rules.verification.rules.content import parse_date
from te_rules.verification.rules.credit import (
    country,
    credit_origin,
    looks_copy,
    next_banking_day,
    origin_in_text,
    other_country,
    presentation_date,
    required_for,
    same_country,
)

CAT = "Shipment documents vs credit"
CAT_PRES = "Presentation"
NO_LC = "No credit in this pack - upload the MT700 (or the LC application) to enable this check."
INV = DocType.COMMERCIAL_INVOICE
BL = DocType.BILL_OF_LADING


# ---------------------------------------------------------------- invoice (UCP 600 Art. 18)
@vrule("VR-040", "Invoice issued by beneficiary to applicant", category=CAT, severity=Sev.MAJOR, applies_to=[INV],
       refs=["UCP600 18(a)(i)", "UCP600 18(a)(ii)", "UCP600 38(g)", "ISBP745 A1", "ISBP745 C2"],
       description="The commercial invoice must appear issued by the beneficiary (or, under a transferred credit, "
                   "the second beneficiary) and made out in the name of the applicant. Abbreviations are equivalent "
                   "to the full words; an invoice in a beneficiary's new name is accepted if it states the former "
                   "name.")
def inv_parties(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc = ctx.lc_doc
    if lc is None:
        yield na(inv_parties, NO_LC)
        return
    s, b = raw(d, "seller_name") or raw(d, "issuer_name"), raw(d, "buyer_name")
    ben, app = raw(lc, "beneficiary_name"), raw(lc, "applicant_name")
    text = (d.text or "").upper()
    bad = []
    if s and ben and not same_party(s, ben):
        if re.search(r"\bFORMERLY\b|\bPREVIOUSLY KNOWN AS\b|\bFORMER(LY)? NAME\b", text) and contains(d.text, ben):
            yield ok(inv_parties, f"Issued by '{s}', which states the beneficiary's former name '{ben}' "
                                  "(ISBP 745 C2).", ev(d, "seller_name"))
            s = None
        elif re.search(r"(?<!NON-)(?<!NON )(?<!NOT )\bTRANSFERABLE\b", lc_text(ctx).upper()):
            yield manual(inv_parties, f"Issued by '{s}', not the beneficiary '{ben}'. The credit is transferable: "
                                      "accept only if it was transferred to this party as second beneficiary "
                                      "(UCP 600 38(g), ISBP 745 C2).", ev(d, "seller_name"))
            s = None
        else:
            bad.append(f"issued by '{s}', beneficiary is '{ben}'")
    if b and app and not same_party(b, app):
        bad.append(f"made out to '{b}', applicant is '{app}'")
    if bad:
        yield fail(inv_parties, "Invoice " + "; ".join(bad) + ".", ev(d, "seller_name"), ev(d, "buyer_name"))
    elif s is None:
        yield ok(inv_parties, f"Made out to the applicant ({b or app}).", ev(d, "buyer_name"))
    else:
        yield ok(inv_parties, f"Issued by the beneficiary ({s}) to the applicant ({b}).", ev(d, "seller_name"),
                 ev(d, "buyer_name"))


@vrule("VR-041", "Invoice amount within the credit", category=CAT, severity=Sev.CRITICAL, applies_to=[INV],
       refs=["UCP600 18(a)(iii)", "UCP600 18(b)", "UCP600 30(a)"],
       description="Invoice in the currency of the credit and not above the credit amount (plus any tolerance).")
def inv_amount(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc = ctx.lc_doc
    if lc is None:
        yield na(inv_amount, NO_LC)
        return
    total, cur = val(d, "total_amount"), val(d, "currency")
    amt, lcur = val(lc, "amount"), val(lc, "currency")
    if cur and lcur and cur != lcur:
        yield fail(inv_amount, f"Invoice in {cur}, credit in {lcur}.", ev(d, "currency"), ev(lc, "currency"))
        return
    if total is None or amt is None:
        yield na(inv_amount, "Amounts not available.")
        return
    limit = amt * (Decimal(100) + tolerance_pct(ctx)) / Decimal(100)
    if total > limit:
        yield fail(inv_amount, f"Invoice {total:,.2f} exceeds the credit ({limit:,.2f}).", ev(d, "total_amount"),
                   ev(lc, "amount"))
    else:
        yield ok(inv_amount, f"Invoice {cur or ''} {total:,.2f} within credit {lcur or ''} {limit:,.2f}.",
                 ev(d, "total_amount"), ev(lc, "amount"))


@vrule("VR-042", "Goods and prices correspond with the credit", category=CAT, severity=Sev.MAJOR, applies_to=[INV],
       refs=["UCP600 18(c)", "ISBP821 C3"],
       description="The invoice goods description must correspond with the credit; unit prices must match the "
                   "proforma/credit. Wording differences are left to the examiner.")
def inv_goods(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    pf = ctx.first(DocType.PROFORMA_INVOICE)
    lines = getattr(d.model, "line_items", [])
    if pf is not None and lines and getattr(pf.model, "line_items", []):
        pf_prices = {normalize_text(li.description.raw)[:30]: li.unit_price.value for li in pf.model.line_items}
        diffs = []
        for i, li in enumerate(lines):
            want = pf_prices.get(normalize_text(li.description.raw)[:30])
            if want is not None and li.unit_price.value is not None and li.unit_price.value != want:
                diffs.append((i, li, want))
        if diffs:
            i, li, want = diffs[0]
            yield fail(inv_goods, f"{len(diffs)} unit price(s) differ from the proforma, e.g. "
                                  f"'{li.description.raw}': {li.unit_price.value} vs {want}.",
                       ev(d, f"line_items[{i}].unit_price", li.unit_price))
            return
        yield ok(inv_goods, f"All {len(lines)} line descriptions and unit prices match the proforma.")
    lc = ctx.lc_doc
    # Only the goods themselves: the first sentence of the description (later sentences usually carry
    # references, prices, origin, which other rules check).
    full = raw(lc, "goods_description") if lc else ""
    goods = normalize_text(re.split(r"\.\s|\n", full or "", maxsplit=1)[0])
    inv_goods_txt = normalize_text(" ".join([raw(d, "goods_description") or ""] +
                                            [li.description.raw or "" for li in lines] + [d.text or ""]))
    if goods and inv_goods_txt:
        def stem(w: str) -> str:  # singular/plural-insensitive: TABLES ~ TABLE, UNITS ~ UNIT
            return w.rstrip("S")[:7]

        have = {stem(w) for w in inv_goods_txt.split()}
        generic = {"PIECES", "UNITS", "GOODS", "ITEMS", "QUANTITY", "PACKED", "WOODEN", "CRATES", "CARTONS",
                   "INVOICE", "DATED", "ORIGIN", "COUNTRY", "PROFORMA", "PRICES", "INCOTERMS", "TERMS"}
        key = {w for w in goods.split() if len(w) > 4 and not w.isdigit() and w not in generic}
        missing = sorted(w for w in key if stem(w) not in have)
        if len(missing) > max(2, len(key) // 3):
            yield fail(inv_goods, "Terms of the LC goods description not found on the invoice: "
                                  + ", ".join(missing[:8]).lower() + ".", ev(d, "goods_description"))
            return
    yield manual(inv_goods, "Read the invoice goods description against field 45A: it must correspond (not "
                            "necessarily mirror) and must not conflict.", ev(d, "goods_description"))


@vrule("VR-043", "Trade term as in the credit", category=CAT, severity=Sev.MAJOR, applies_to=[INV],
       refs=["UCP600 18(c)", "ISBP821 C8"], description="The invoice must show the trade term of the credit.")
def inv_incoterm(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc = ctx.lc_doc
    want = (raw(lc, "incoterm") or "").upper() if lc else ""
    got = (raw(d, "incoterm") or "").upper()
    if not want:
        yield na(inv_incoterm, NO_LC if lc is None else "Trade term not stated in the LC application.")
    elif not got:
        yield fail(inv_incoterm, f"Credit requires {want}; no trade term found on the invoice.", ev(d, "incoterm"),
                   severity=Sev.MINOR)
    elif normalize_text(want).split()[0] != normalize_text(got).split()[0]:
        yield fail(inv_incoterm, f"Invoice shows {got}, credit requires {want}.", ev(d, "incoterm"),
                   ev(lc, "incoterm"))
    else:
        yield ok(inv_incoterm, f"Trade term {got} {raw(d, 'incoterm_place') or ''} as required.".strip(),
                 ev(d, "incoterm"))


# ---------------------------------------------------------------- transport (UCP 600 Art. 20 / 23)
def shipment_window(ctx: PackContext) -> tuple[date | None, date | None, str]:
    """(earliest, latest, source) from 44C, or the period of 44D ('BETWEEN 10 JAN 2027 AND 31 JAN 2027'; 'from',
    'to', 'until' and 'between' include the dates named, UCP 600 3)."""
    lc = ctx.lc_doc
    latest = val(lc, "latest_shipment_date") if lc else None
    period = (raw(lc, "shipment_period") or "") if lc else ""
    if not period and lc is not None:
        m = re.search(r":44D:\s*(.+)", lc.text or "")
        period = m.group(1) if m else ""
    d8 = r"(\d{1,2}[ -][A-Z]{3,9}[ -]\d{4}|\d{6})"
    m = re.search(rf"(?:BETWEEN|FROM)\s+{d8}\s+(?:AND|TO|UNTIL|TILL)\s+{d8}", period.upper())
    if not m:
        return None, latest, "44C"

    def day(s: str) -> date | None:
        if s.isdigit():
            try:
                return date(2000 + int(s[:2]), int(s[2:4]), int(s[4:]))
            except ValueError:
                return None
        return parse_date(s.replace("-", " "))

    first, last = day(m.group(1)), day(m.group(2))
    return first, latest or last, "44D" if latest is None else "44C"


@vrule("VR-044", "Shipped within the shipment period", category=CAT, severity=Sev.CRITICAL,
       applies_to=[BL, DocType.AIR_WAYBILL], refs=["UCP600 3", "UCP600 20(a)(ii)", "UCP600 23(a)(iii)",
                                                     "UCP600 29(c)"],
       description="The date of shipment (on-board / flight date) must not be later than the latest shipment date "
                   "(44C) and must fall within any shipment period (44D: 'between ... and ...' includes both "
                   "dates). A bank closure that extends the expiry date does not extend the latest shipment date.")
def shipped_on_time(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc = ctx.lc_doc
    earliest, latest, src = shipment_window(ctx) if lc else (None, None, "")
    f = "on_board_date" if d.doc_type == BL else "flight_date"
    shipped = val(d, f) or val(d, "issue_date")
    if (latest is None and earliest is None) or shipped is None:
        yield na(shipped_on_time, NO_LC if lc is None else "Shipment date not available.")
    elif earliest is not None and shipped < earliest:
        yield fail(shipped_on_time, f"Shipped {shipped:%d-%b-%Y}, before the shipment period starts "
                                    f"({earliest:%d-%b-%Y}, field 44D).", ev(d, f), ev(lc, "shipment_period"))
    elif latest is None:
        yield ok(shipped_on_time, f"Shipped {shipped:%d-%b-%Y}, within the shipment period.", ev(d, f))
    elif shipped > latest and src == "44D":
        yield fail(shipped_on_time, f"Shipped {shipped:%d-%b-%Y}, after the end of the shipment period "
                                    f"{latest:%d-%b-%Y} (field 44D).", ev(d, f), ev(lc, "shipment_period"))
    elif shipped > latest:
        yield fail(shipped_on_time, f"Shipped {shipped:%d-%b-%Y}, after the latest shipment date "
                                    f"{latest:%d-%b-%Y}.", ev(d, f), ev(lc, "latest_shipment_date"))
    else:
        yield ok(shipped_on_time, f"Shipped {shipped:%d-%b-%Y}, on or before {latest:%d-%b-%Y}.", ev(d, f))


@vrule("VR-045", "Ports / route as in the credit", category=CAT, severity=Sev.CRITICAL, applies_to=[BL],
       refs=["UCP600 20(a)(iii)"],
       description="Port of loading and port of discharge must be those stated in the credit ('any port in X' = a "
                   "port in that country). When the credit names a place of taking in charge / final destination "
                   "(44A / 44B), a multimodal transport document must show them (UCP 600 19(a)(iii)).")
def bl_ports(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc = ctx.lc_doc
    if lc is None:
        yield na(bl_ports, NO_LC)
        return
    bad = []
    for f in ("port_of_loading", "port_of_discharge"):
        want, got = raw(lc, f), raw(d, f)
        if not want or not got:
            continue
        anywhere = re.match(r"ANY (?:SEA)?PORTS? (?:IN|OF) (?:THE )?(.+)", want.strip().upper())
        if anywhere:
            if other_country(got, anywhere.group(1)):
                bad.append(f"{f.replace('_', ' ')} '{got}' is not in {anywhere.group(1).title()} as the credit "
                           "requires")
        elif not same_place(want, got):
            bad.append(f"{f.replace('_', ' ')} '{got}' vs credit '{want}'")
    up = (d.text or "").upper()
    for f, tag in (("place_of_receipt", "44A"), ("place_of_delivery", "44B")):
        want = raw(lc, f)
        if not want or want.upper().startswith("ANY "):
            continue
        got = (raw(d, f) or "").strip(" -")
        if got and same_place(want, got):
            continue
        if not got:
            if not contains(up, want.split(",")[0]):
                bad.append(f"no {f.replace('_', ' ')} shown - the credit's carriage starts / ends at '{want}' "
                           f"(field {tag}); a port-to-port document does not cover it")
        else:
            bad.append(f"{f.replace('_', ' ')} '{got}' vs credit '{want}' (field {tag})")
    if bad:
        yield fail(bl_ports, "; ".join(bad) + ".", ev(d, "port_of_loading"), ev(d, "port_of_discharge"))
    else:
        yield ok(bl_ports, f"{raw(d, 'port_of_loading')} to {raw(d, 'port_of_discharge')} as required.",
                 ev(d, "port_of_loading"), ev(d, "port_of_discharge"))


@vrule("VR-046", "Consignee and notify party as required", category=CAT, severity=Sev.MAJOR, applies_to=[BL],
       refs=["UCP600 14(d)", "ISBP821 E12"],
       description="B/L made out 'to order of' the bank named in the credit and notifying the applicant.")
def bl_consignee(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc = ctx.lc_doc
    text = lc_text(ctx).upper()
    m = re.search(r"(?:MADE OUT |CONSIGNED )?TO (?:THE )?ORDER OF ([A-Z0-9 .&'-]+?)(?:,\s*([A-Z][A-Z .'-]{2,25}?))?"
                  r"\s*(?:,|\bMARKED\b|\bNOTIFY\b|$)", text)
    cons, notify = raw(d, "consignee") or "", raw(d, "notify_party") or ""
    if lc is None:
        yield na(bl_consignee, NO_LC)
        return
    issues = []
    if m and not contains(cons, m.group(1).strip()):
        issues.append(f"consignee '{cons}', credit requires 'to order of {m.group(1).strip().title()}'")
    elif m and m.group(2) and not re.match(r"(?:MARKED|NOTIFY|SHOWING|FREIGHT)\b", m.group(2)):
        bank, city = m.group(1).strip(), m.group(2).strip()
        rest = cons.upper().split(bank, 1)[1] if bank in cons.upper() else ""
        if normalize_text(rest) and not contains(rest, city):
            issues.append(f"consignee '{cons}' names another branch / place - the credit requires 'to order of "
                          f"{bank.title()}, {city.title()}'")
    if "NOTIFY APPLICANT" in text and raw(lc, "applicant_name") and not same_party(notify.split(",")[0],
                                                                                     raw(lc, "applicant_name")):
        issues.append(f"notify party '{notify}' is not the applicant")
    if issues:
        yield fail(bl_consignee, "; ".join(issues) + ".", ev(d, "consignee"), ev(d, "notify_party"))
    else:
        yield ok(bl_consignee, f"Consignee '{cons}', notify '{notify.split(',')[0]}' as required.",
                 ev(d, "consignee"))


@vrule("VR-047", "Clean, on board, freight and full set", category=CAT, severity=Sev.CRITICAL, applies_to=[BL],
       refs=["UCP600 20(a)(i)", "UCP600 20(a)(ii)", "UCP600 20(a)(iv)", "UCP600 22", "UCP600 27", "ISBP745 A6",
             "ISBP821 E25"],
       description="Carrier named (not needed on a charter party B/L the credit accepts, UCP 600 22); clean (no "
                   "clause declaring defective goods or packaging - the word 'clean' is not needed); on board, and "
                   "not shipped on deck (UCP 600 26(a)); "
                   "freight marked as the credit requires (prepaid, collect or 'payable as per charter party') or as "
                   "the trade term implies; full set of originals issued as stated; the signatory's capacity "
                   "(carrier, master, owner, charterer or named agent) shown - whether it "
                   "is actually signed is VR-006. A copy B/L asked for by the credit is not examined under these "
                   "original-document rules.")
def bl_terms(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    item = required_for(ctx, BL)
    if looks_copy(d) and (item is None or item.copies_only):
        yield na(bl_terms, "Copy of the bill of lading: UCP 600 Art. 20 applies to originals only; the copy is "
                           "examined against the credit's own terms and for conflicting data (ISBP 745 A6).")
        return
    up = (d.text or "").upper()
    lc_up = lc_text(ctx).upper()
    issues, good = [], []
    charter = (re.search(r"CHARTER[- ]?PARTY", (raw(d, "title") or "") + " " + up)
               and re.search(r"CHARTER[- ]?PARTY (?:BILLS? OF LADING|B/LS?)", lc_up))
    if charter:  # UCP 600 22: signed by the master, owner, charterer or their agent; no carrier need be named
        good.append("charter party B/L accepted by the credit (UCP 600 22: no carrier name needed)")
    elif raw(d, "carrier_name") or re.search(r"\bCARRIER\b", up):
        good.append(f"carrier {raw(d, 'carrier_name') or 'named'}")
    else:
        issues.append("carrier not named")
    if foul := foul_clause(raw(d, "clauses"), d.text):
        issues.append(f"clause declaring a defective condition of the goods or packaging: '{foul}' (not clean)")
    else:
        good.append("clean")
    flat = re.sub(r"\s+", " ", up)
    if on_deck := re.search(r"(?<!MAY BE )\b(?:SHIPPED|LOADED|STOWED) ON DECK\b|\bON DECK AT SHIPPER'?S'? RISK\b",
                            flat):
        issues.append(f"'{on_deck.group(0).lower()}' - goods loaded on deck are not acceptable (UCP 600 26(a))")
    if val(d, "on_board_date") or "SHIPPED ON BOARD" in up or "ON BOARD" in up:
        good.append("on board")
    else:
        issues.append("no on-board notation")
    term = (raw(ctx.lc_doc, "incoterm") or "").upper()
    freight = (raw(d, "freight") or "").upper() or up
    marked = re.search(r"FREIGHT (PREPAID|COLLECT|PAYABLE AS PER CHARTER[- ]?PARTY)", lc_up)
    if marked and "CHARTER" in marked.group(1):
        if re.search(r"AS PER CHARTER[- ]?PARTY", freight):
            good.append("freight payable as per charter party")
        else:
            issues.append(f"freight marked '{(raw(d, 'freight') or 'not shown').lower()}', credit requires "
                          "'freight payable as per charter party'")
    elif marked and marked.group(1) == "COLLECT":
        if "COLLECT" in freight:
            good.append("freight collect")
        else:
            issues.append("freight not marked collect")
    elif term.startswith(("CIF", "CFR", "CPT", "CIP")) or marked:
        if "PREPAID" in freight:
            good.append("freight prepaid")
        else:
            issues.append("freight not marked prepaid")
    n = val(d, "originals_issued")
    m = re.search(r"(\d)\s*/\s*(\d)\s*ORIGINAL", lc_up) or re.search(r"FULL SET", lc_up)
    if n is not None:
        if m and m.lastindex and int(m.group(2)) != n:
            issues.append(f"{n} originals issued, credit calls for {m.group(2)}")
        else:
            good.append(f"{n} original(s)")
    elif m:
        issues.append("number of originals issued not shown")
    if re.search(r"\bAS (THE )?(CARRIER|MASTER|OWNER|CHARTERER)|AGENT (FOR|ON BEHALF OF)", up) \
            or raw(d, "signatory_capacity"):
        good.append("signing capacity shown (carrier / master / owner / charterer / agent)")
    else:
        issues.append("signatory capacity (carrier/master/agent) not shown")
    if issues:
        yield fail(bl_terms, sentence("; ".join(issues)) + ".", ev(d, "freight"), ev(d, "originals_issued"))
    else:
        yield ok(bl_terms, sentence(", ".join(good)) + ".", ev(d, "on_board_date"), ev(d, "freight"))


@vrule("VR-048", "Transport document type allowed", category=CAT, severity=Sev.CRITICAL,
       applies_to=[DocType.AIR_WAYBILL, BL], refs=["UCP600 14(a)", "UCP600 19-25"],
       description="The transport document must be the kind the credit calls for (an air waybill does not satisfy a "
                   "credit calling for ocean bills of lading, and vice versa).")
def transport_kind(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    text = lc_text(ctx).upper()
    if not text:
        yield na(transport_kind, NO_LC)
        return
    wants_bl = bool(re.search(r"BILLS? OF LADING|\bB/L\b", text))
    wants_awb = bool(re.search(r"AIR ?WAYBILL|\bAWB\b", text))
    if d.doc_type == DocType.AIR_WAYBILL and wants_bl and not wants_awb:
        route = " to ".join(filter(None, [raw(ctx.lc_doc, "port_of_loading"), raw(ctx.lc_doc, "port_of_discharge")]))
        yield fail(transport_kind, "The credit calls for ocean bills of lading" + (f" ({route})" if route else "")
                   + "; an air waybill is not acceptable. If it was included only as an alternative, remove it "
                     "from the presentation.")
    elif d.doc_type == BL and wants_awb and not wants_bl:
        yield fail(transport_kind, "The credit calls for an air waybill; a bill of lading is not acceptable.")
    else:
        yield ok(transport_kind, "Transport document type is the one the credit calls for.")


@vrule("VR-049", "Presented in time, at the right place", category=CAT_PRES, severity=Sev.CRITICAL,
       applies_to=CREDIT,
       refs=["UCP600 6(d)", "UCP600 14(c)", "UCP600 29(a)", "UCP600 29(c)", "ISBP745 A6"],
       description="The presentation must be made at the place of expiry on or before the expiry date. When an "
                   "original transport document is presented, also within the presentation period after shipment "
                   "(21 calendar days unless the credit states another period). If the last day falls on a day the "
                   "bank is closed, it moves to the next banking day; the latest shipment date never moves. For a "
                   "copy transport document the period applies only if the credit says so. Presentation date: the "
                   "day the documents were received (in training mode, the draft's date).")
def presented_in_time(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    if ctx.lc_doc is None or d.id != ctx.lc_doc.id:
        return  # checked once, on the reference credit (the MT700 when there is one)
    shipped, tdoc = shipment_date(ctx)
    pres, how = presentation_date(ctx)
    if not ctx.of(*SHIPMENT):
        yield na(presented_in_time, "No shipment documents in this pack yet - nothing has been presented.")
        return
    expiry = val(d, "expiry_date")
    if pres is None or expiry is None:
        yield na(presented_in_time, "Presentation date or expiry date not available.")
        return
    originals = [t for t in ctx.of(BL, DocType.AIR_WAYBILL) if not looks_copy(t)]
    explicit = val(d, "presentation_period_days")
    period = explicit or 21
    last, basis = expiry, f"expiry {expiry:%d-%b-%Y}"
    if shipped is not None and (originals or explicit):
        by_period = shipped + timedelta(days=period)
        if by_period < expiry:
            last, basis = by_period, f"shipment {shipped:%d-%b-%Y} + {period} days"
    extended = next_banking_day(last)
    place = raw(d, "expiry_place")
    evid = (ev(d, "expiry_date"), ev(tdoc, "on_board_date") if tdoc is not None else None)
    if pres > extended:
        yield fail(presented_in_time, f"Presented {pres:%d-%b-%Y} ({how}); the last day was {last:%d-%b-%Y} "
                                      f"({basis}).", *evid)
    elif pres > last:
        yield ok(presented_in_time, f"Presented {pres:%d-%b-%Y} ({how}). The last day {last:%d-%b-%Y} ({basis}) was "
                                    f"a weekend, so it moves to {extended:%d-%b-%Y} (UCP 600 29(a)).", *evid)
        yield manual(presented_in_time, "Confirm the bank at the place of presentation was closed on "
                                        f"{last:%d-%b-%Y} - the extension applies only to a closed bank.")
    else:
        note = "" if originals or explicit else " Only copy transport documents: no presentation period applied " \
                                               "(ISBP 745 A6)."
        yield ok(presented_in_time, f"Presented {pres:%d-%b-%Y} ({how}), on or before the last day "
                                    f"{last:%d-%b-%Y} ({basis}).{note}", *evid)
    if place:
        yield manual(presented_in_time, f"Confirm the documents were presented at the place of expiry: {place}.",
                     ev(d, "expiry_place"))


# ---------------------------------------------------------------- insurance (UCP 600 Art. 28)
@vrule("VR-050", "Insured amount and currency", category=CAT, severity=Sev.CRITICAL,
       applies_to=[DocType.INSURANCE_DOCUMENT], refs=["UCP600 28(f)(i)", "UCP600 28(f)(ii)"],
       description="Cover in the currency of the credit for at least the percentage the credit requires. If it "
                   "states none: 110% of the CIF/CIP value; if that value cannot be found from the documents, 110% "
                   "of the greater of the amount drawn (draft) and the gross invoice value.")
def ins_amount(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    inv, lc = ctx.first(INV), ctx.lc_doc
    term = (raw(inv, "incoterm") or raw(lc, "incoterm") or "").upper()
    drawn = val(ctx.first(DocType.DRAFT_BILL_OF_EXCHANGE), "amount")
    total = val(inv, "total_amount")
    if total is not None and term.startswith(("CIF", "CIP")):
        base, basis = total, f"the {term[:3]} value on the invoice"
    else:  # UCP 600 28(f)(ii): greater of the amount requested for honour and the gross invoice value
        candidates = [v for v in (total, drawn) if v is not None]
        base = max(candidates) if candidates else (val(lc, "amount") if lc else None)
        why = f"the invoice is on {term or 'no'} terms" if inv is not None else "there is no invoice"
        def fig(v: Decimal | None) -> str:
            return f"{v:,.2f}" if v is not None else "(none)"
        basis = (f"UCP 600 28(f)(ii) as {why}: the greater of the draft {fig(drawn)} and the invoice {fig(total)}"
                 if candidates else "the credit amount")
    amt, cur = val(d, "insured_amount"), val(d, "currency")
    want_cur = val(lc, "currency") if lc else val(inv, "currency")
    if amt is None or base is None:
        yield na(ins_amount, "Insured amount or invoice value not available.")
        return
    pct = val(lc, "insurance_coverage_pct") if lc else None
    if pct is None:
        m = re.search(r"(\d{3})\s*(PERCENT|PCT|%)", lc_text(ctx).upper())
        pct = Decimal(m.group(1)) if m else Decimal(110)
    need = (base * Decimal(pct) / Decimal(100)).quantize(Decimal("0.01"))
    if cur and want_cur and cur != want_cur:
        yield fail(ins_amount, f"Insurance in {cur}, credit in {want_cur}.", ev(d, "currency"))
    elif amt < need:
        stated = re.search(r"\bCI[FP] VALUE\W{0,3}(?:[A-Z]{3}\s*)?([\d,]+(?:\.\d{2})?)", (d.text or "").upper())
        also = ""
        if stated and (sv := Decimal(stated.group(1).replace(",", ""))) != base:
            sneed = (sv * Decimal(pct) / Decimal(100)).quantize(Decimal("0.01"))
            also = (f" The document's own CIF value, {sv:,.2f}, would need {sneed:,.2f}"
                    + (" - also not met." if amt < sneed else " - met, but that value is not the one UCP 600 uses here."))
        yield fail(ins_amount, f"Insured {amt:,.2f} is below {pct}% of {base:,.2f} = {need:,.2f} ({basis}).{also}",
                   ev(d, "insured_amount"), ev(inv, "total_amount"))
    else:
        yield ok(ins_amount, f"Insured {cur or ''} {amt:,.2f} >= {pct}% of {base:,.2f} ({need:,.2f}; {basis}).",
                 ev(d, "insured_amount"))


@vrule("VR-051", "Cover effective by the shipment date", category=CAT, severity=Sev.CRITICAL,
       applies_to=[DocType.INSURANCE_DOCUMENT], refs=["UCP600 28(e)"],
       description="The insurance document must be dated, or show cover effective, no later than the shipment date.")
def ins_date(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    shipped, tdoc = shipment_date(ctx)
    issued, eff = val(d, "issue_date"), val(d, "cover_effective_date")
    if shipped is None or issued is None:
        yield na(ins_date, "Shipment date or insurance date not available.")
    elif issued > shipped and not (eff and eff <= shipped):
        yield fail(ins_date, f"Insurance dated {issued:%d-%b-%Y}, after shipment {shipped:%d-%b-%Y}.",
                   ev(d, "issue_date"), ev(tdoc, "on_board_date"))
    else:
        yield ok(ins_date, f"Insurance dated {issued:%d-%b-%Y}, not after shipment {shipped:%d-%b-%Y}.",
                 ev(d, "issue_date"))


@vrule("VR-052", "Risks, claims place and negotiability as required", category=CAT, severity=Sev.MAJOR,
       applies_to=[DocType.INSURANCE_DOCUMENT], refs=["UCP600 28(g)", "UCP600 28(h)", "ISBP821 K"],
       description="Every risk named in the credit must be covered; claims payable where required; issued in "
                   "negotiable form / endorsed when required.")
def ins_terms(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    req = lc_text(ctx).upper()
    if not req:
        yield na(ins_terms, NO_LC)
        return
    have = normalize_text(" ".join(filter(None, [raw(d, "risks_covered"), d.text])))
    issues, good = [], []
    for label, need_rx, have_rx in (("Institute Cargo Clauses (A)", r"CARGO CLAUSES\s*\(?A\)?", r"CARGO CLAUSES A"),
                                    ("Institute Cargo Clauses (B)", r"CARGO CLAUSES\s*\(?B\)?", r"CARGO CLAUSES B"),
                                    ("Institute Cargo Clauses (C)", r"CARGO CLAUSES\s*\(?C\)?", r"CARGO CLAUSES C"),
                                    ("War clauses", r"WAR CLAUSES|WAR RISKS?", r"WAR"),
                                    ("Strikes clauses", r"STRIKES? CLAUSES|STRIKES", r"STRIKES?")):
        if re.search(need_rx, req):
            (good if re.search(have_rx, have) else issues).append(label)
    m = re.search(r"CLAIMS? PAYABLE (?:AT|IN) ([A-Z]+)", req)
    if m:
        place = m.group(1)
        if contains(raw(d, "claims_payable_at") or d.text, place):
            good.append(f"claims payable in {place.title()}")
        else:
            issues.append(f"claims payable in {place.title()}")
    if "NEGOTIABLE FORM" in req or "ENDORSED" in req:
        if re.search(r"ENDORSED IN BLANK|BLANK ENDORSED|ASSIGNED TO|TO ORDER", (d.text or "").upper()):
            good.append("negotiable / endorsed")
        else:
            issues.append("negotiable form / endorsement")
    if issues:
        yield fail(ins_terms, "Not evidenced: " + ", ".join(issues) + ".", ev(d, "risks_covered"),
                   ev(d, "claims_payable_at"))
    elif good:
        yield ok(ins_terms, "Covered as required: " + ", ".join(good) + ".", ev(d, "risks_covered"))
    else:
        yield na(ins_terms, "The credit names no specific risks.")


# ---------------------------------------------------------------- other documents
@vrule("VR-053", "Origin certificate as required", category=CAT, severity=Sev.MAJOR,
       applies_to=[DocType.CERTIFICATE_OF_ORIGIN],
       refs=["UCP600 14(f)", "ISBP745 L1", "ISBP745 L2", "ISBP745 L3", "ISBP745 L4", "ISBP821 L"],
       description="The certificate must certify the origin the credit requires, relate to the invoiced goods, be in "
                   "the form the credit names (e.g. a CEPA / GSP / preferential certificate) and be issued by the "
                   "entity the credit names. 'Chamber of Commerce' is also met by a Chamber of Commerce and Industry "
                   "or similar chamber; if the credit names no issuer, any entity, including the beneficiary, may "
                   "issue it.")
def co_terms(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    req = lc_text(ctx).upper()
    if not req:
        yield na(co_terms, NO_LC)
        return
    item = required_for(ctx, DocType.CERTIFICATE_OF_ORIGIN)
    item_text = item.text if item else req
    origin = raw(d, "country_of_origin") or origin_in_text(d.text) or ""
    m = re.search(r"GOODS ARE OF ([A-Z]+) ORIGIN|(?:COUNTRY OF )?ORIGIN(?: OF GOODS)?\s*:\s*([A-Z]+)\b", item_text)
    want = (m.group(1) or m.group(2)) if m else None
    want = want or credit_origin(ctx)
    issuer = (raw(d, "issuer_name") or "").upper()
    head = (d.text or "")[:600].upper()
    issues, good, checks = [], [], []
    if want and not same_country(want, origin):
        issues.append(f"origin '{origin.title() or 'not shown'}', credit requires {country(want).title()}")
    elif origin:
        good.append(f"origin {origin.title()}")
    # issuer named by the credit (ISBP L3 / L4)
    m = re.search(r"ISSUED BY (?:AN? |THE )?(?:RECOGNI[SZ]ED )?([A-Z0-9 .,&'-]+?)(?:,|\.| CERTIFYING| SHOWING| "
                  r"INDICATING| STATING|$)", item_text)
    named = m.group(1).strip() if m else ""
    if "CHAMBER" in named:
        if "CHAMBER" in issuer or "CHAMBER" in head:
            good.append(f"issued by {raw(d, 'issuer_name') or 'a chamber'}")
        else:
            issues.append("not issued by a chamber of commerce / industry as the credit requires")
    elif re.search(r"BENEFICIARY|EXPORTER|MANUFACTURER", named):
        good.append("issuer acceptable (a chamber naming the beneficiary as exporter also complies, ISBP L4)")
    elif named:
        if issuer and (same_party(issuer, named) or contains(issuer, named) or contains(named, issuer)):
            good.append(f"issued by {raw(d, 'issuer_name')}")
        else:
            checks.append(f"the credit asks for issue by '{named.title()}'; this one is issued by "
                          f"'{(raw(d, 'issuer_name') or 'unknown').title()}' - confirm it is that entity")
    else:
        good.append("no issuer named in the credit, any entity may issue it")
    # required form (L2)
    form = re.search(r"\b(CEPA|GSP|FORM\s+A|AIFTA|SAFTA|APTA|PREFERENTIAL|NON[- ]PREFERENTIAL)\b", item_text)
    if form:
        f = form.group(1)
        aliases = {"CEPA": r"CEPA|COMPREHENSIVE ECONOMIC PARTNERSHIP", "GSP": r"GSP|GENERALI[SZ]ED SYSTEM",
                   "FORM A": r"FORM\s+A\b"}
        rx = aliases.get(re.sub(r"\s+", " ", f), re.escape(f))
        if re.search(rx, (d.text or "").upper()):
            good.append(f"{f} certificate as the credit requires")
        else:
            issues.append(f"not the {f} certificate the credit requires (no {f} reference on the document)")
    # relates to the invoiced goods (L1)
    inv = ctx.first(INV)
    ref, inv_no = raw(d, "invoice_reference"), raw(inv, "document_number")
    if ref and inv_no:
        if norm_ref(inv_no) in norm_ref(ref):
            good.append(f"relates to invoice {ref}")
        else:
            issues.append(f"quotes invoice {ref}, but the invoice presented is {inv_no}")
    evid = (ev(d, "country_of_origin"), ev(d, "issuer_name"))
    if issues:
        yield fail(co_terms, sentence("; ".join(issues)) + ".", *evid)
    else:
        yield ok(co_terms, sentence(", ".join(good)) + ".", *evid)
    for c in checks:
        yield manual(co_terms, sentence(c) + ".", ev(d, "issuer_name"))


_INDEPENDENT = re.compile(r"INDEPENDENT|THIRD[- ]PARTY|SURVEYOR|INSPECTION (?:AGENCY|COMPANY|FIRM)|SGS|"
                          r"BUREAU VERITAS|INTERTEK|COTECNA|LLOYD'?S", re.I)
_OWN_ISSUER = re.compile(r"ISSUED BY (?:THE )?(?:MANUFACTURER|PRODUCER|MILL|BENEFICIARY|SELLER|SUPPLIER|EXPORTER|SHIPPER)",
                         re.I)


@vrule("VR-054", "Inspection independent, before shipment, conforming", category=CAT, severity=Sev.MAJOR,
       applies_to=[DocType.INSPECTION_CERTIFICATE], refs=["UCP600 14(f)", "ISBP821 Q"],
       description="Issued by the party the credit names: an independent agency when the credit asks for one (then "
                   "never the beneficiary); the beneficiary may issue it when the credit names the manufacturer / "
                   "beneficiary or names no issuer. The certificate must state that the goods conform. Timing against "
                   "shipment is checked by VR-071.")
def inspection(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    issues, good = [], []
    issuer = raw(d, "issuer_name") or ""
    lc = ctx.lc_doc
    ben = raw(lc, "beneficiary_name") if lc else raw(ctx.first(INV), "seller_name")
    item = required_for(ctx, DocType.INSPECTION_CERTIFICATE, d)
    wording = item.text if item else ""
    independent = bool(_INDEPENDENT.search(wording)) and not _OWN_ISSUER.search(wording)
    if issuer and ben and same_party(issuer, ben):
        if independent:
            issues.append("issued by the beneficiary itself, but the credit asks for an independent issuer")
        else:
            good.append(f"issued by {issuer} (the beneficiary"
                        + (", as the credit's issuer)" if _OWN_ISSUER.search(wording) else "; the credit names no "
                           "independent issuer)"))
    elif issuer:
        good.append(f"issued by {issuer}")
    concl = (raw(d, "conclusion") or d.text or "").upper()
    if re.search(r"NOT CONFORM|DOES NOT CONFORM|REJECT|DEFECT(S|IVE) FOUND|FAILED", concl):
        issues.append("result is not conforming")
    elif re.search(r"CONFORM|SATISFACTORY|PASSED|IN ACCORDANCE|COMPL(Y|IES|IANT)", concl):
        good.append("goods conform")
    if issues:
        yield fail(inspection, sentence("; ".join(issues)) + ".", ev(d, "issuer_name"), ev(d, "issue_date"))
    else:
        yield ok(inspection, sentence(", ".join(good)) + "." if good else "No issues found.", ev(d, "conclusion"))


_FOUL = re.compile(
    r"\b(?:DAMAGED|DAMAGE|TORN|STAINED|WET|BROKEN|LEAK(?:ING|Y|S)?|STOVE(?: IN)?|CRUSHED|DENTED|HOLED|PUNCTURED|"
    r"BURST|RUST(?:Y|ED)|CHAFED|SOILED|CONTAMINATED|SLACK|PILFER(?:ED|AGE)|EXPOSED|UNPROTECTED|"
    r"(?:INSUFFICIENT(?:LY)?|INADEQUATE(?:LY)?|IMPROPER(?:LY)?) PACK\w*|SECOND[- ]?HAND (?:CASES|PACKING|BAGS|DRUMS)|"
    r"OLD (?:AND|&) USED)\b")
_NOT_A_CLAUSE = re.compile(r"LIABL|RESPONSIB|CONDITIONS OF CARRIAGE|UNLESS OTHERWISE|HAGUE|CLAIMS? FOR|"
                           r"\b(?:NO|NOT|WITHOUT|FREE FROM)\s+(?:VISIBLE\s+|APPARENT\s+)?(?:\w+\s+)?DAMAGE")


def foul_clause(clauses: str | None, text: str | None) -> str | None:
    """The first clause or remark declaring a defective condition of the goods or packaging (UCP 600 27).

    Printed carriage terms (liability, 'unless otherwise stated') and negations ('no visible damage') are not
    clauses."""
    for line in ((clauses or "") + "\n" + (text or "")).upper().splitlines():
        line = " ".join(line.split())
        if line and _FOUL.search(line) and not _NOT_A_CLAUSE.search(line):
            return line[:160]
    return None


_TENOR_BASIS = (("B/L date", r"BILL OF LADING|\bB/?L\b|ON BOARD"), ("air waybill date", r"AIR ?WAYBILL|\bAWB\b"),
                ("shipment date", r"SHIPMENT|DISPATCH"), ("invoice date", r"INVOICE"),
                ("acceptance", r"ACCEPTANCE"), ("presentation", r"PRESENTATION|NEGOTIATION"), ("sight", r"SIGHT"))


def _tenor(text: str | None) -> tuple[int, str] | None:
    """'90 DAYS AFTER BILL OF LADING DATE' -> (90, 'B/L date'); 'AT SIGHT' -> (0, 'sight'); unreadable -> None."""
    u = " ".join((text or "").upper().split())
    if m := re.search(r"(\d{1,3})\s*DAYS?\s*(?:AFTER|FROM)?\s*(.*)", u):
        basis = next((name for name, pat in _TENOR_BASIS if re.search(pat, m.group(2))), None)
        return (int(m.group(1)), basis) if basis else None
    return (0, "sight") if re.search(r"\bSIGHT\b", u) else None


def _tenor_label(t: tuple[int, str]) -> str:
    return "at sight" if t == (0, "sight") else f"{t[0]} days after {t[1]}"


def _drawee_name(ctx: PackContext, req: str) -> str | None:
    """The bank the draft must be drawn on, by name: 42a when it is a name, else the credit's own wording
    ('DRAFTS ... DRAWN ON <bank>'), else the issuing bank when 42a is the issuer's BIC or is absent."""
    lc = ctx.lc_doc
    drawee = raw(lc, "drawee") if lc else None
    if drawee and not is_bic(drawee):
        return drawee
    if m := re.search(r"DRAFTS?\b[^.]*?\bDRAWN (?:AT SIGHT )?ON ([A-Z0-9 &'()-]+?)(?:,|\.|\s+FOR\b|$)", req, re.M):
        return m.group(1).strip()
    issuer = (raw(lc, "issuing_bank") or raw(lc, "sender_bic") or "") if lc else ""
    if not drawee or (is_bic(issuer) and issuer[:8] == drawee[:8]):
        return issuing_bank_name(ctx)
    return None


@vrule("VR-055", "Draft drawn as required", category=CAT, severity=Sev.MAJOR,
       applies_to=[DocType.DRAFT_BILL_OF_EXCHANGE], refs=["UCP600 6(c)", "ISBP821 B"],
       description="Draft for the invoice value (never above the credit amount), at the tenor stated in the credit "
                   "(42C), drawn on the bank named in the credit - never on the applicant - and marked as drawn "
                   "under the credit.")
def draft_terms(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    inv, lc = ctx.first(INV), ctx.lc_doc
    issues: list[tuple[str, str]] = []  # (problem, field of the draft it concerns)
    good: list[str] = []
    amt, total = val(d, "amount"), val(inv, "total_amount")
    ccy, lc_ccy = (raw(d, "currency") or "").upper(), (raw(lc, "currency") or "").upper()
    if ccy and lc_ccy and ccy != lc_ccy:
        issues.append((f"Currency {ccy}; the credit is in {lc_ccy}.", "currency"))
    if amt is not None and total is not None:
        if amt != total:
            issues.append((f"Amount {amt:,.2f} differs from the invoice total {total:,.2f}.", "amount"))
        else:
            good.append(f"amount = invoice {amt:,.2f}")
    elif amt is not None and (lc_amt := val(lc, "amount")) is not None:
        cap = Decimal(lc_amt) * (1 + tolerance_pct(ctx) / 100)
        if amt > cap:
            issues.append((f"Amount {amt:,.2f} exceeds the credit amount ({cap:,.2f} with tolerance).", "amount"))
        else:
            good.append(f"amount {amt:,.2f} within the credit amount")
    req = lc_text(ctx).upper()
    want = _tenor(raw(lc, "drafts_at")) if lc else None
    if want is None and ("AT SIGHT" in req or "SIGHT PAYMENT" in req):
        want = (0, "sight")
    if want is not None:
        if _tenor(raw(d, "tenor")) == want:
            good.append(f"tenor {_tenor_label(want)}")
        else:
            issues.append((f"Tenor '{raw(d, 'tenor') or 'not shown'}'; the credit calls for drafts "
                           f"{_tenor_label(want)}.", "tenor"))
    drawee = raw(lc, "drawee") if lc else None  # MT700 42a
    bank = _drawee_name(ctx, req)
    drawn_on = raw(d, "drawee") or ""
    first_line = drawn_on.split("\n")[0].split(",")[0]
    applicant = raw(lc, "applicant_name") if lc else None
    name = bank.split(",")[0].strip() if bank else None  # "GULF MERIDIAN BANK PJSC, DUBAI" -> without its city
    if drawn_on and applicant and same_party(first_line, applicant):
        issues.append((f"Drawn on the applicant, {first_line.strip()}: a credit must not be available by drafts drawn "
                       "on the applicant (UCP 600 6(c))" + (f"; the credit requires {name}." if name else "."),
                       "drawee"))
    elif name:
        if same_party(first_line, name) or contains(drawn_on, name):
            good.append(f"drawn on {name}")
        else:
            issues.append((f"Drawn on '{first_line.strip() or 'nobody shown'}'; the credit requires drafts drawn on "
                           f"{name}.", "drawee"))
    elif drawee and is_bic(drawee):
        yield manual(draft_terms, f"The credit names the drawee by BIC {drawee}: confirm the draft is drawn on "
                                  "that bank.", ev(d, "drawee"))
    if ctx.lc_number and norm_ref(ctx.lc_number) not in norm_ref(d.text):
        issues.append(("Not marked as drawn under the credit (the credit number is not on the draft).",
                       "lc_number_reference"))
    elif ctx.lc_number:
        good.append("marked as drawn under the credit")
    for problem, field in issues:
        yield fail(draft_terms, problem, ev(d, field))
    if not issues and good:
        yield ok(draft_terms, "Draft " + ", ".join(good) + ".", ev(d, "amount"), ev(d, "drawee"), ev(d, "tenor"))
    elif not issues:
        yield na(draft_terms, NO_LC if lc is None else "Nothing on the draft could be compared with the credit.")
