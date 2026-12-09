"""F. What the credit asks each document to show, who must issue it, and data that must not conflict across the
presentation beyond the field-by-field checks (UCP 600 14(d), 14(f), 18(c); ISBP 745 A, C, K, L, M, P)."""
from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from te_domain.documents import DocType

from te_rules.verification.framework import (
    PackContext,
    Sev,
    VDoc,
    VResult,
    ev,
    fail,
    na,
    ok,
    raw,
    vrule,
)
from te_rules.verification.rules.common import (
    SHIPMENT,
    lc_text,
    norm_ref,
    same_party,
    same_place,
    shipment_date,
)
from te_rules.verification.rules.credit import (
    _goods_text,
    credit_quantity,
    invoice_quantity,
    required_for,
    unit_key,
)

CAT = "Shipment documents vs credit"
CAT_CONS = "Consistency across documents"
NO_LC = "No credit in this pack - upload the MT700 (or the LC application) to enable this check."
INV, BL = DocType.COMMERCIAL_INVOICE, DocType.BILL_OF_LADING
BEN = DocType.BENEFICIARY_CERTIFICATE
CERTS = (DocType.INSPECTION_CERTIFICATE, DocType.WEIGHT_LIST, DocType.BENEFICIARY_CERTIFICATE,
         DocType.CERTIFICATE_OF_ORIGIN, DocType.PACKING_LIST)
CONTAINER = re.compile(r"\b([A-Z]{3}[UJZ])\s?(\d{6})\s?-?\s?(\d)\b")


def containers(text: str | None) -> list[str]:
    """ISO 6346 container numbers printed on a document, normalised ('AGLU 812340-9' -> 'AGLU8123409'), in order."""
    return list(dict.fromkeys("".join(m) for m in CONTAINER.findall((text or "").upper())))


def _up(d: VDoc) -> str:
    return (d.text or "").upper()


def _dec(s: str) -> Decimal | None:
    try:
        return Decimal(s.replace(",", ""))
    except InvalidOperation:
        return None


_DATE_FORMATS = ("%d %B %Y", "%d %b %Y", "%d-%b-%Y", "%d-%B-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%m-%Y")


def parse_date(s: str) -> date | None:
    s = re.sub(r"(\d)(?:ST|ND|RD|TH)\b", r"\1", s.upper().replace(",", " "))
    s = re.sub(r"\s+", " ", s).strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


# ---------------------------------------------------------------- data the credit asks a document to show
_VERB = re.compile(r"\b(?:SHOWING|INDICATING|EVIDENCING|STATING|BEARING|MENTIONING|CONFIRMING|CERTIFYING|COVERING|"
                   r"QUOTING)\b")
# (in the credit item, on the document, what it is)
_MENTIONS: list[tuple[str, str, str]] = [
    (r"\bIEC\b", r"\bIEC\b", "the applicant's IEC"),
    (r"\bGSTIN\b", r"\bGSTIN\b", "the applicant's GSTIN"),
    (r"\bLOT NUMBERS?\b", r"\bLOT\s*(?:NOS?\b|NUMBERS?\b|#|:?\s*[A-Z]{0,4}-?\d)", "lot numbers"),
    (r"\bSEAL NUMBERS?\b", r"\bSEALS?\b", "seal numbers"),
    (r"\bCAST NUMBERS?\b", r"\bCASTS?\b", "cast numbers"),
    (r"\bESTIMATED TIME OF ARRIVAL\b|\bETA\b", r"ESTIMATED TIME OF ARRIVAL|\bETA\b", "the estimated time of arrival"),
    (r"\bVESSEL NAME\b|\bNAME OF (?:THE )?VESSEL\b", r"\bVESSEL\b|\bM/?V\b", "the vessel name"),
    (r"\bWEIGHBRIDGE\b", r"\bWEIGHBRIDGE\b", "weighbridge weights"),
    (r"\bDIMENSIONS\b", r"\bDIMENSIONS?\b", "dimensions"),
    (r"\bBY COURIER\b", r"\bCOURIER\b", "despatch by courier"),
    (r"\bBY E-?MAIL\b", r"\bE-?MAIL\b", "advice by e-mail"),
]


def _asked(item_text: str) -> str:
    """The part of a 46A item that says what the document must show (after 'showing', 'confirming' ...)."""
    m = _VERB.search(item_text)
    return item_text[m.start():] if m else ""


def _contract_ref(ctx: PackContext) -> str | None:
    m = re.search(r"\bCONTRACT (?:NO\.?|NUMBER)\s*:?\s*([A-Z0-9][A-Z0-9/.-]*[A-Z0-9])", _goods_text(ctx))
    return m.group(1) if m else None


@vrule("VR-073", "Shows the data the credit asks for", category=CAT, severity=Sev.MAJOR, applies_to=SHIPMENT,
       refs=["UCP600 14(d)", "ISBP745 A26", "ISBP745 C2"],
       description="Where 46A says a document must show something (the applicant's IEC/GSTIN, the HS code, contract "
                   "number, lot / cast / container / seal numbers, the vessel name or ETA, weighbridge weights, a "
                   "warranty period ...), it must appear on that document, and as stated.")
def shows_required_data(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    item = required_for(ctx, d.doc_type, d)
    if item is None:
        yield na(shows_required_data, NO_LC if ctx.lc_doc is None else "The credit does not list this document.")
        return
    asked, up = _asked(item.text), re.sub(r"\s+", " ", _up(d))
    if not asked:
        yield na(shows_required_data, "The credit item does not say what the document must show.")
        return
    missing, seen = [], []
    for in_item, on_doc, label in _MENTIONS:
        if re.search(in_item, asked):
            (seen if re.search(on_doc, up) else missing).append(label)
    if re.search(r"\bCONTAINER(?: AND SEAL)? NUMBERS?\b", asked):
        (seen if containers(up) else missing).append("container numbers")
    for code in re.findall(r"\bHS CODE\s*:?\s*(\d{4}\.?\d{2}(?:\.?\d{2})?)", asked):
        rx = r"\b" + r"\.?".join(re.findall(r"\d{2}", code.replace(".", ""))) + r"\b"
        (seen if re.search(rx, up) else missing).append(f"HS code {code}")
    if re.search(r"\bCONTRACT (?:NUMBER|NO)\b", asked):
        ref = _contract_ref(ctx)
        found = norm_ref(ref) in norm_ref(up) if ref else bool(re.search(r"\bCONTRACT\b", up))
        (seen if found else missing).append(f"contract number {ref}" if ref else "the contract number")
    if d.doc_type in CERTS:
        for n, unit in re.findall(r"\bFOR (\d+) (?:\(\w+\) )?(MONTHS|YEARS|DAYS)\b", asked):
            if re.search(rf"\b{n}\)?\s*(?:\(\w+\)\s*)?{unit[:-1]}S?\b", up):
                seen.append(f"{n} {unit.lower()}")
            else:
                missing.append(f"the {n} {unit.lower()} the credit states")
    if re.search(r"\bWEIGHBRIDGE\b", asked) and re.search(r"\bESTIMATE[DS]?\b", up):
        missing.append("actual (weighbridge) weights, but the weights shown are estimated")
    if missing:
        yield fail(shows_required_data, f"Not shown as the credit ({item.label}) requires: "
                                        + "; ".join(missing) + ".", ev(d, "title"))
    elif seen:
        yield ok(shows_required_data, "Shows " + ", ".join(seen) + " as the credit asks.")
    else:
        yield na(shows_required_data, "Nothing the credit asks this document to show is checked automatically.")


# ---------------------------------------------------------------- who issues a document, and where
_THIRD_PARTY = re.compile(r"LAB|LABORATOR|SURVEY|INSPECTION|INSPECTORATE|TESTING|CERTIFICATION|SGS|BUREAU VERITAS|"
                          r"INTERTEK|CONTROL UNION|COTECNA")
_SAME_ISSUER = re.compile(r"\bBY THE SAME (?:INSPECTION |SURVEY |CERTIFICATION |TESTING )?(?:AGENCY|COMPANY|"
                          r"SURVEYORS?|INSPECTORS?|LABORATORY|ORGANI[SZ]ATION)\b")
_PLACE = re.compile(r"PLACE OF (?:SURVEY|INSPECTION|SAMPLING|LOADING SURVEY)|(?:SURVEYED|INSPECTED|SAMPLED) AT|"
                    r"SURVEY (?:CARRIED OUT|PERFORMED|CONDUCTED) AT")


def survey_place(d: VDoc, *ports: str | None) -> str | None:
    """The place of survey / inspection: the field, else the text after its label - the first of the next few lines
    that names one of the ports (the text of a form often interleaves its columns)."""
    if raw(d, "place_of_inspection"):
        return raw(d, "place_of_inspection")
    up = _up(d)
    m = _PLACE.search(up)
    if not m:
        return None
    after = [ln.strip(" :|") for ln in re.split(r"\n|\|", up[m.end():m.end() + 400]) if ln.strip(" :|")][:4]
    return next((ln for ln in after for p in ports if p and same_place(p, ln)), after[0] if after else None)


def _issuer(d: VDoc) -> str | None:
    return raw(d, "issuer_name")


@vrule("VR-074", "Issued by the party, and at the place, the credit names", category=CAT, severity=Sev.MAJOR,
       applies_to=(DocType.INSPECTION_CERTIFICATE, DocType.WEIGHT_LIST, DocType.PACKING_LIST),
       refs=["UCP600 14(f)", "ISBP745 A31", "ISBP745 Q4"],
       description="A certificate the credit says is issued by the manufacturer / beneficiary must not come from a "
                   "laboratory or surveyor; one 'issued by the same agency' as another must have the same issuer; one "
                   "to be issued 'at the port of loading' must not show a survey at the port of discharge.")
def issued_as_required(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc = ctx.lc_doc
    item = required_for(ctx, d.doc_type, d)
    if lc is None or item is None:
        yield na(issued_as_required, NO_LC if lc is None else "The credit does not list this document.")
        return
    issuer, ben = _issuer(d), raw(lc, "beneficiary_name")
    issues, good = [], []
    if re.search(r"\bISSUED BY THE (?:MANUFACTURER|BENEFICIARY|SELLER|EXPORTER|SHIPPER|PRODUCER|MILL)\b", item.text):
        if issuer and ben and not same_party(issuer, ben) and _THIRD_PARTY.search(issuer.upper()):
            issues.append(f"issued by '{issuer}', a third party - the credit requires it issued by the "
                          "manufacturer / beneficiary")
        elif issuer:
            good.append(f"issued by {issuer}")
    if _SAME_ISSUER.search(item.text):  # this certificate must come from the issuer of the other one(s)
        ref = next((o for o in ctx.of(d.doc_type) if o.id != d.id and _issuer(o)
                    and not _SAME_ISSUER.search((required_for(ctx, o.doc_type, o) or item).text)), None)
        if ref is not None and issuer and not same_party(issuer, _issuer(ref)):
            issues.append(f"issued by '{issuer}', but the credit requires the same agency as {ref.filename} "
                          f"('{_issuer(ref)}')")
        elif ref is not None and issuer:
            good.append(f"issued by the same agency as {ref.filename}")
    if re.search(r"\bAT (?:THE )?(?:PORT OF LOADING|LOADING PORT|PORT OF SHIPMENT)\b", item.text):
        pol, pod = raw(lc, "port_of_loading"), raw(lc, "port_of_discharge")
        place = survey_place(d, pod, pol)
        if place and pod and pol and same_place(pod, place) and not same_place(pol, place):
            issues.append(f"survey / inspection at '{place}' (the port of discharge) - the credit requires it at "
                          f"the port of loading ({pol})")
        elif place:
            good.append(f"place of survey {place}")
    if issues:
        yield fail(issued_as_required, sentence_join(issues), ev(d, "issuer_name"))
    elif good:
        yield ok(issued_as_required, sentence_join(good))
    else:
        yield na(issued_as_required, "The credit names no issuer or place for this document.")


def sentence_join(parts: list[str]) -> str:
    s = "; ".join(parts)
    return s[:1].upper() + s[1:] + "."


# ---------------------------------------------------------------- beneficiary's certificate: done, and in time
_FUTURE = re.compile(r"\b(?:WILL|SHALL) (?:BE )?(?:SENT|SEND|DESPATCH(?:ED)?|DISPATCH(?:ED)?|FORWARD(?:ED)?|"
                     r"COURIER(?:ED)?|ADVISE[DS]?|E-?MAIL(?:ED)?)\b")
_ACTION_DATE = re.compile(r"\b(?:SENT|DESPATCHED|DISPATCHED|FORWARDED|COURIERED|ADVISED|E-?MAILED|E-?MAIL|COURIER)\b"
                          r".{0,220}?\bON\s+(\d{1,2}(?:ST|ND|RD|TH)?[ -][A-Z]{3,9},?[ -]\d{4}|\d{1,2}[./-]\d{1,2}"
                          r"[./-]\d{4})", re.S)


@vrule("VR-075", "Beneficiary's certificate evidences the action, in time", category=CAT, severity=Sev.MAJOR,
       applies_to=[BEN], refs=["UCP600 14(d)", "ISBP745 A12", "ISBP745 P2"],
       description="A beneficiary's certificate must certify that the required action has been done - a promise "
                   "that it 'will be' done does not comply - and, where the credit sets a time ('within 2 days "
                   "after shipment'), any date it gives for the action must fall within it.")
def ben_cert_action(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    item = required_for(ctx, BEN, d)
    if item is None:
        yield na(ben_cert_action, NO_LC if ctx.lc_doc is None else "The credit does not list this certificate.")
        return
    up = re.sub(r"\s+", " ", _up(d))
    if m := _FUTURE.search(up):
        yield fail(ben_cert_action, f"Worded as a future action ('{m.group(0).lower()}'): the certificate must "
                                    "evidence that the action has been done.", ev(d, "title"))
        return
    lim = re.search(r"WITHIN (\d+) (?:\(\w+\) )?(?:CALENDAR |WORKING |BANKING )?DAYS (?:AFTER|FROM|OF) (?:THE )?"
                    r"(?:EACH )?(?:DATE OF )?(?:SHIPMENT|B/L DATE|BILL OF LADING DATE|LOADING)", item.text)
    shipped, src = shipment_date(ctx)
    m = _ACTION_DATE.search(up)
    done = (parse_date(m.group(1).replace("-", " ")) or parse_date(m.group(1))) if m else None
    if lim and shipped and done:
        latest = shipped + timedelta(days=int(lim.group(1)))
        if done > latest:
            yield fail(ben_cert_action, f"Action dated {done:%d-%b-%Y}: the credit requires it within "
                                        f"{lim.group(1)} days after shipment ({shipped:%d-%b-%Y}), i.e. by "
                                        f"{latest:%d-%b-%Y}.", ev(d, "issue_date"), ev(src, "on_board_date"))
            return
        yield ok(ben_cert_action, f"Action dated {done:%d-%b-%Y}, within {lim.group(1)} days after shipment.")
        return
    yield ok(ben_cert_action, "Certifies the action as done.")


# ---------------------------------------------------------------- HS code
_HS_CREDIT = re.compile(r"\bHS CODE\s*:?\s*(\d{4})\.?(\d{2})(?:\.?(\d{2}))?")
_HS_DOC = re.compile(r"\b(\d{4})\.(\d{2})(?:\.(\d{2}))?\b")


@vrule("VR-076", "HS code as in the credit", category=CAT_CONS, severity=Sev.MAJOR, applies_to=SHIPMENT,
       refs=["UCP600 14(d)", "ISBP745 A23"],
       description="An HS code shown on any document must not conflict with the HS code stated in the credit.")
def hs_code(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    want = {"".join(x for x in m if x) for m in _HS_CREDIT.findall(lc_text(ctx).upper())}
    if not want:
        yield na(hs_code, NO_LC if ctx.lc_doc is None else "The credit states no HS code.")
        return
    headings = {w[:4] for w in want}
    fields = [raw(d, "hs_code") or ""] + [li.hs_code.raw or "" for li in getattr(d.model, "line_items", [])]
    found = {"".join(x for x in m if x) for m in _HS_DOC.findall(_up(d) + " " + " ".join(fields))
             if m[0] in headings}
    bad = sorted(c for c in found if not any(c.startswith(w) or w.startswith(c) for w in want))
    if bad:
        yield fail(hs_code, f"HS code {', '.join(f'{c[:4]}.{c[4:]}' for c in bad)} conflicts with the credit's "
                            f"{', '.join(sorted(f'{w[:4]}.{w[4:]}' for w in want))}.", ev(d, "goods_description"))
    elif found:
        yield ok(hs_code, "HS code as in the credit.")
    else:
        yield na(hs_code, "No HS code shown on this document.")


# ---------------------------------------------------------------- goods data that conflicts with 45A
_RATIO = re.compile(r"\(\s*(\d{1,3})\s*:\s*(\d{1,3})\s*\)")
_LIMIT = re.compile(r"\b([A-Z][A-Z0-9]{2,})\s+(MIN|MAX)(?:IMUM)?\.?\s+(\d+(?:\.\d+)?)\s*(?:PCT|%|PERCENT)")


@vrule("VR-078", "Goods data does not conflict with the credit", category=CAT_CONS, severity=Sev.MAJOR,
       applies_to=SHIPMENT, refs=["UCP600 14(d)", "UCP600 18(c)", "ISBP745 C3"],
       description="Specification data a document repeats from the goods description (a mix ratio such as 80:20, a "
                   "minimum or maximum content) must be the same as in the credit.")
def goods_conflict(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    goods = _goods_text(ctx)
    if not goods.strip():
        yield na(goods_conflict, NO_LC)
        return
    up = _up(d)
    issues, checked = [], False
    ratios = {f"{a}:{b}" for a, b in _RATIO.findall(goods)}
    if ratios:
        for a, b in _RATIO.findall(up):
            checked = True
            if f"{a}:{b}" not in ratios:
                issues.append(f"ratio {a}:{b}, credit {', '.join(sorted(ratios))}")
    limits = {(p, op): Decimal(v) for p, op, v in _LIMIT.findall(goods)}
    for p, op, v in _LIMIT.findall(up):
        if (p, op) in limits:
            checked = True
            if Decimal(v) != limits[(p, op)]:
                issues.append(f"{p.lower()} {op.lower()} {v} pct, credit {op.lower()} {limits[(p, op)]} pct")
    if issues:
        yield fail(goods_conflict, "Conflicts with the credit's goods description: " + "; ".join(issues) + ".",
                   ev(d, "goods_description"))
    elif checked:
        yield ok(goods_conflict, "Specification data as in the credit.")
    else:
        yield na(goods_conflict, "No specification data to compare.")


# ---------------------------------------------------------------- certificate results vs minimum content
_MIN_SPEC = re.compile(r"\b([A-Z][A-Z ()]{2,30}?)\s+MIN(?:IMUM)?\.?\s+(\d{2,3}(?:\.\d+)?)\s*(?:PCT|%|PERCENT)")


@vrule("VR-077", "Certificate results meet the credit's minimum content", category=CAT, severity=Sev.MAJOR,
       applies_to=[DocType.INSPECTION_CERTIFICATE], refs=["UCP600 14(d)", "ISBP745 Q8"],
       description="Results on a quality / analysis / mill test certificate must not show a value below a minimum "
                   "content stated in the credit (e.g. purity min 99.5 pct) - even if the certificate says the goods "
                   "conform. Only high minimum contents (50 pct and over) are checked automatically.")
def results_meet_spec(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    specs = [(p.strip(), Decimal(v)) for p, v in _MIN_SPEC.findall(_goods_text(ctx)) if Decimal(v) >= 50]
    if not specs:
        yield na(results_meet_spec, "The credit states no minimum content to check results against.")
        return
    values = [x for x in (_dec(v) for v in re.findall(r"(?<![\d.,])(\d{2,3}\.\d{1,4})(?![\d.,])", _up(d))) if x]
    low = [(p, lim, x) for p, lim in specs for x in values if lim - 1 <= x < lim]
    if low:
        p, lim, x = min(low, key=lambda t: t[2])
        yield fail(results_meet_spec, f"Result {x} is below the credit's minimum {lim} pct ({p.lower()}); "
                                      f"{len(low)} result(s) below the minimum.", ev(d, "conclusion"))
    elif any(lim - 1 <= x for _, lim in specs for x in values):
        yield ok(results_meet_spec, "Results meet the credit's minimum content.")
    else:
        yield na(results_meet_spec, "No results for the credit's minimum content found on this certificate.")


# ---------------------------------------------------------------- unit price
_PRICE = re.compile(r"\b([A-Z]{3})\s*(\d[\d,]*\.\d{2})\s*(?:PER\s+[A-Z]+|/\s*[A-Z]+|EACH)\b")


@vrule("VR-079", "Unit price as in the credit", category=CAT, severity=Sev.MAJOR, applies_to=[INV],
       refs=["UCP600 18(c)", "UCP600 30(a)", "ISBP745 C3"],
       description="Where the credit states a unit price (and not 'about' it), the invoice unit prices must be that "
                   "price.")
def unit_price(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    goods = _goods_text(ctx)
    prices = {_dec(v) for _, v in _PRICE.findall(goods)}
    prices.discard(None)
    if not prices or re.search(r"\b(?:ABOUT|APPROX\w*|CIRCA)\s+[A-Z]{3}\s*\d", goods):
        yield na(unit_price, NO_LC if ctx.lc_doc is None else "No firm unit price stated in the credit.")
        return
    lines = [(i, li) for i, li in enumerate(getattr(d.model, "line_items", [])) if li.unit_price.value is not None]
    bad = [(i, li) for i, li in lines if li.unit_price.value not in prices]
    if bad:
        i, li = bad[0]
        yield fail(unit_price, f"Unit price {li.unit_price.value:,.2f} ({li.description.raw or 'line ' + str(i + 1)})"
                               f" is not a price stated in the credit ({', '.join(f'{p:,.2f}' for p in sorted(prices))})"
                               ".", ev(d, f"line_items[{i}].unit_price", li.unit_price))
    elif lines:
        yield ok(unit_price, "Unit prices as stated in the credit.")
    else:
        yield na(unit_price, "No unit prices read from the invoice.")


# ---------------------------------------------------------------- what the credit forbids
_FORBID = re.compile(r"\b(COMMERCIAL INVOICES?|INVOICES?|BILLS? OF LADING|TRANSPORT DOCUMENTS?|(?:ALL )?DOCUMENTS)\s+"
                     r"(?:MUST|SHOULD|SHALL) NOT (?:INCLUDE|SHOW|MENTION|INDICATE|BEAR|CONTAIN|STATE)\s+(?:ANY\s+)?"
                     r"([A-Z][A-Z ,'/-]{2,60}?)\s*(?:[.;\n]|$)")


def _forbid_types(subject: str) -> tuple[DocType, ...]:
    if "INVOICE" in subject:
        return (INV,)
    if "LADING" in subject or "TRANSPORT" in subject:
        return (BL, DocType.AIR_WAYBILL)
    return SHIPMENT


@vrule("VR-080", "No data the credit forbids", category=CAT, severity=Sev.MAJOR, applies_to=SHIPMENT,
       refs=["UCP600 14(d)", "ISBP745 A21"],
       description="Where the credit says a document must not show something ('the invoice must not include "
                   "interest'), it must not appear on that document.")
def forbidden(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    rules = [(subj, what) for subj, what in _FORBID.findall(lc_text(ctx).upper()) if d.doc_type in _forbid_types(subj)]
    if not rules:
        yield na(forbidden, NO_LC if ctx.lc_doc is None else "The credit forbids nothing on this document.")
        return
    up = _up(d)
    hits = []
    for _, what in rules:
        for term in re.split(r",|\bOR\b|\bAND\b", what):
            term = term.strip()
            if len(term) > 2 and (m := re.search(rf"(?<!NO )(?<!NOT )(?<!EXCLUDING )\b{re.escape(term)}\b", up)):
                hits.append(m.group(0).lower())
    if hits:
        yield fail(forbidden, f"Shows {', '.join(sorted(set(hits)))}, which the credit says it must not.",
                   ev(d, "title"))
    else:
        yield ok(forbidden, "Shows nothing the credit forbids.")


# ---------------------------------------------------------------- bulk quantity across documents
_QTY_TXT = re.compile(r"(?<![\d.,])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*(MT|MTS|METRIC TONS?|TONNES?|KGS?|"
                      r"KILOGRAMS?)\b")


def _qty_on(d: VDoc, unit: str, near: Decimal) -> list[Decimal]:
    """Quantities in the credit's unit printed on the document, within 15 % of 'near' (not gross weights)."""
    out = []
    up = _up(d)
    for m in _QTY_TXT.finditer(up):
        if unit_key(m.group(2)) != unit_key(unit) or re.search(r"GROSS\W{0,3}\S{0,12}\W{0,3}$", up[max(0, m.start()
                                                                                                    - 25):m.start()]):
            continue
        q = _dec(m.group(1))
        if q is not None and near and abs(q - near) <= near * Decimal("0.15"):
            out.append(q)
    return out


@vrule("VR-081", "Bulk quantity agrees across documents", category=CAT_CONS, severity=Sev.MAJOR,
       applies_to=SHIPMENT, refs=["UCP600 14(d)", "ISBP745 C2", "ISBP745 L3"],
       description="A bulk quantity (in tonnes or kilograms, as in the credit) shown on the invoice must be the one "
                   "on the transport document, and other documents must not show a different quantity of the goods.")
def bulk_quantity(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    q = credit_quantity(ctx)
    if q is None or q.counted:
        yield na(bulk_quantity, "No bulk quantity in the credit.")
        return
    inv = ctx.first(INV)
    inv_q = invoice_quantity(inv, q.unit) if inv else None
    bl = ctx.first(BL)
    near = inv_q or q.qty
    bl_q = _qty_on(bl, q.unit, near) if bl is not None and bl.id != d.id else []
    if d.doc_type == INV:
        mine, ref, ref_doc = ([inv_q] if inv_q is not None else []), bl_q, bl
    else:
        mine = _qty_on(d, q.unit, near)
        ref, ref_doc = (bl_q, bl) if bl_q else (([inv_q], inv) if inv_q is not None and d.doc_type != BL else ([],
                                                                                                         None))
    if not mine or not ref:
        yield na(bulk_quantity, "No bulk quantity on this document to compare.")
    elif any(m == r for m in mine for r in ref):
        yield ok(bulk_quantity, f"Quantity {mine[0]:,} {q.unit.lower()} as on {ref_doc.filename}.")
    else:
        yield fail(bulk_quantity, f"Quantity {mine[0]:,} {q.unit.lower()} here vs {ref[0]:,} on "
                                  f"{ref_doc.filename}.", ev(d, "total_quantity"))

