"""E. Consistency across the pack and screening (UCP 600 14(d): data must not conflict)."""
from __future__ import annotations

import re
from collections.abc import Iterator
from decimal import Decimal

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
    sentence,
    val,
    vrule,
    warn,
)
from te_rules.verification.rules.common import (
    ALL_KNOWN,
    SHIPMENT,
    container_check_digit_ok,
    contains,
    lc_text,
    norm_ref,
    peers,
    same_party,
)
from te_rules.verification.rules.content import containers

CAT = "Consistency across documents"

_NUMERIC = {"gross_weight": "gross weight", "net_weight": "net weight", "number_of_packages": "number of packages",
            "total_quantity": "total quantity", "measurement_cbm": "measurement (CBM)"}


@vrule("VR-060", "Weights, packages and quantities agree", category=CAT, severity=Sev.MAJOR, applies_to=SHIPMENT,
       refs=["UCP600 14(d)", "ISBP821 A22"],
       description="Gross/net weight, number of packages, total quantity and measurement must be the same on every "
                   "document that shows them.")
def numbers_agree(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    """When most documents agree on a figure and one does not, only that one is discrepant: the documents that agree
    pass, naming the one that differs."""
    compared, conflicts, outliers = [], [], []
    for f, label in _NUMERIC.items():
        mine = val(d, f)
        if mine is None:
            continue
        others = [(o, val(o, f)) for o in peers(ctx, d) if val(o, f) is not None]
        if not others:
            continue
        compared.append(label)
        differ = [(o, v) for o, v in others if abs(Decimal(v) - Decimal(mine)) > Decimal("0.5")]
        if not differ:
            continue
        agree = len(others) - len(differ)
        # my value is the majority if every differing value is held by fewer documents than mine (me included)
        groups: dict[Decimal, int] = {}
        for _, v in differ:
            key = next((k for k in groups if abs(k - Decimal(v)) <= Decimal("0.5")), Decimal(v))
            groups[key] = groups.get(key, 0) + 1
        if agree + 1 > max(groups.values()):
            outliers.append(f"{label} {mine:,} (as on {agree + 1} documents) - "
                            + ", ".join(f"{o.filename} shows {v:,}" for o, v in differ) + ", reported there")
        else:
            o, v = differ[0]
            conflicts.append((label, mine, o, v, f))
    if conflicts:
        label, mine, o, v, f = conflicts[0]
        yield fail(numbers_agree, "; ".join(f"{lbl} {m:,} here vs {vv:,} on {oo.filename}"
                                            for lbl, m, oo, vv, _ in conflicts) + ".", ev(d, f), ev(o, f))
    elif outliers:
        yield ok(numbers_agree, "Agrees with the other documents: " + "; ".join(outliers) + ".")
    elif compared:
        yield ok(numbers_agree, "Same " + ", ".join(compared) + " as the other documents.")
    else:
        yield na(numbers_agree, "No weights/quantities to compare with other documents.")


_IDS = [  # (field on this doc, doc type that owns the id, field there, label)
    ("bl_reference", DocType.BILL_OF_LADING, "document_number", "B/L number"),
    ("invoice_reference", DocType.COMMERCIAL_INVOICE, "document_number", "invoice number"),
    ("proforma_reference", DocType.PROFORMA_INVOICE, "document_number", "proforma number"),
    ("import_permit_reference", DocType.IMPORT_PERMIT, "document_number", "import permit number"),
]


@vrule("VR-061", "References, container and vessel agree", category=CAT, severity=Sev.MAJOR, applies_to=ALL_KNOWN,
       refs=["UCP600 14(d)"],
       description="Numbers quoted on one document (B/L, invoice, proforma, permit) must match the actual document; "
                   "container and vessel must be the same everywhere; container numbers must pass the ISO 6346 "
                   "check digit (made-up numbers usually fail it).")
def ids_agree(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    for cn in re.findall(r"\b[A-Z]{4}\s?\d{6}\s?\d\b", (raw(d, "container_number") or raw(d, "container_numbers")
                                                        or "").upper()):
        if container_check_digit_ok(cn) is False:
            msg = f"Container number {cn} fails the ISO 6346 check digit - it may not be a real container."
            if ctx.training_mode:
                yield warn(ids_agree, msg + " (Reported as info in training mode.)", ev(d, "container_number"),
                           severity=Sev.INFO)
            else:
                yield warn(ids_agree, msg, ev(d, "container_number"))
    checked, bad = [], []
    for f, owner_type, owner_f, label in _IDS:
        quoted = raw(d, f)
        owner = ctx.first(owner_type)
        actual = raw(owner, owner_f)
        if not quoted or not actual or d.doc_type == owner_type:
            continue
        checked.append(label)
        if norm_ref(actual) not in norm_ref(quoted):
            bad.append((f"quotes {label} '{quoted}', actual is '{actual}'", f, owner, owner_f))
    mine = raw(d, "container_number") or raw(d, "container_numbers")
    if mine:
        for o in peers(ctx, d):
            theirs = raw(o, "container_number") or raw(o, "container_numbers")
            if theirs:
                checked.append("container")
                a, b = set(norm_ref(x)[:11] for x in mine.replace(",", "/").split("/")), norm_ref(theirs)
                if not any(x and x in b for x in a):
                    bad.append((f"container '{mine}' vs '{theirs}' on {o.filename}", "container_number", o,
                                "container_number"))
                break
    bl = next((o for o in peers(ctx, d) if o.doc_type == DocType.BILL_OF_LADING), None)
    on_bl, here = (containers(bl.text) if bl is not None else []), containers(d.text)
    if on_bl and here:
        checked.append("container list")
        extra = [c for c in here if c not in on_bl]
        if extra:
            bad.append((f"container(s) {', '.join(extra[:5])} not on the bill of lading {bl.filename}",
                        "container_number", bl, "container_numbers"))
    vessel = raw(d, "vessel_name")
    if vessel and bl and raw(bl, "vessel_name"):
        checked.append("vessel")
        a, b = norm_ref(vessel.split("/")[0]), norm_ref(raw(bl, "vessel_name").split("/")[0])
        if a not in b and b not in a:
            bad.append((f"vessel '{vessel}' vs B/L '{raw(bl, 'vessel_name')}'", "vessel_name", bl, "vessel_name"))
    if bad:
        _, f, owner, owner_f = bad[0]
        yield fail(ids_agree, sentence("; ".join(b[0] for b in bad)) + ".", ev(d, f), ev(owner, owner_f))
    elif checked:
        yield ok(ids_agree, "Consistent " + ", ".join(dict.fromkeys(checked)) + " with the other documents.")
    else:
        yield na(ids_agree, "No cross-references to compare.")


@vrule("VR-062", "Parties consistent / no third-party documents", category=CAT, severity=Sev.MAJOR,
       applies_to=(DocType.PACKING_LIST, DocType.BILL_OF_LADING, DocType.AIR_WAYBILL, DocType.INSURANCE_DOCUMENT,
                   DocType.DRAFT_BILL_OF_EXCHANGE, DocType.CERTIFICATE_OF_ORIGIN),
       refs=["UCP600 14(k)", "UCP600 14(l)", "ISBP745 A1", "ISBP745 L6", "47A condition"],
       description="The shipper / consignor / exporter on a document need not be the beneficiary (UCP 600 14(k)) "
                   "unless the credit says third-party documents are not acceptable; a draft must be drawn by the "
                   "beneficiary. The applicant must appear as notify party where shown. Abbreviations are "
                   "equivalent to the full words.")
def parties(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    lc = ctx.lc_doc
    ben = raw(lc, "beneficiary_name") if lc else raw(ctx.first(DocType.COMMERCIAL_INVOICE), "seller_name")
    app = raw(lc, "applicant_name") if lc else raw(ctx.first(DocType.COMMERCIAL_INVOICE), "buyer_name")
    if not ben:
        yield na(parties, "Beneficiary unknown (no LC application or invoice).")
        return
    req = lc_text(ctx).upper()
    m = re.search(r"THIRD[- ]PARTY DOCUMENTS? (?:ARE |IS )?NOT (?:ACCEPTABLE|ALLOWED|PERMITTED)([^.\n]*)", req)
    prohibited = bool(m)
    label = {DocType.CERTIFICATE_OF_ORIGIN: "CERTIFICATE OF ORIGIN", DocType.INSURANCE_DOCUMENT: "INSURANCE",
             DocType.PACKING_LIST: "PACKING LIST", DocType.BILL_OF_LADING: "BILL", DocType.AIR_WAYBILL: "AIR"}
    exempt = bool(m) and "EXCEPT" in m.group(1) and label.get(d.doc_type, "~") in m.group(1)
    field_ = {DocType.PACKING_LIST: "exporter", DocType.BILL_OF_LADING: "shipper", DocType.AIR_WAYBILL: "shipper",
              DocType.INSURANCE_DOCUMENT: "insured_party", DocType.DRAFT_BILL_OF_EXCHANGE: "drawer",
              DocType.CERTIFICATE_OF_ORIGIN: "exporter"}[d.doc_type]
    who = raw(d, field_)
    issues = []
    third_party = bool(who) and not same_party(who.split(",")[0], ben) and not contains(who, ben)
    must_be_ben = d.doc_type == DocType.DRAFT_BILL_OF_EXCHANGE or (prohibited and not exempt)
    if third_party and must_be_ben:
        why = "drafts are drawn by the beneficiary" if d.doc_type == DocType.DRAFT_BILL_OF_EXCHANGE else \
            "the credit does not accept third-party documents"
        issues.append(f"{field_.replace('_', ' ')} is '{who}', not the beneficiary {ben} ({why})")
    for f in ("consignee", "notify_party"):
        v = raw(d, f)
        if v and app and f == "notify_party" and not contains(v, app.split(" LLC")[0]):
            issues.append(f"notify party '{v}' is not the applicant")
    if issues:
        yield fail(parties, sentence("; ".join(issues)) + ".", ev(d, field_))
    elif third_party:
        yield ok(parties, f"{sentence(field_.replace('_', ' '))} is '{who}', not the beneficiary: acceptable, "
                          "the credit does not prohibit third-party documents (UCP 600 14(k)).", ev(d, field_))
    else:
        yield ok(parties, f"{sentence(field_.replace('_', ' '))}: {who or '-'} (beneficiary); parties consistent.",
                 ev(d, field_))


@vrule("VR-063", "Sanctions and high-risk screening", category=CAT, severity=Sev.CRITICAL, applies_to=ALL_KNOWN,
       refs=["FATF R.6/R.7", "OFAC / UN / EU / UK lists"],
       description="Parties, vessel and ports on the document are screened against sanctions and high-risk lists. "
                   "Any hit goes to compliance; it is never auto-cleared.")
def screening(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    if ctx.screening is None:
        yield na(screening, "Screening service not configured.")
        return
    party_fields = ("seller_name", "buyer_name", "shipper", "consignee", "notify_party", "carrier_name",
                    "insured_party", "exporter", "issuer_name", "applicant_name", "beneficiary_name", "importer_name",
                    "supplier_name", "trade_name", "drawee", "drawer", "company_name")
    subjects = [("party", raw(d, f), f) for f in party_fields if raw(d, f)]
    subjects += [("vessel", raw(d, "vessel_name"), "vessel_name")] if raw(d, "vessel_name") else []
    subjects += [("port", raw(d, f), f) for f in ("port_of_loading", "port_of_discharge", "country_of_origin")
                 if raw(d, f)]
    hits = ctx.screening([(t, v, f) for t, v, f in subjects if v])
    if hits:
        h = hits[0]
        yield fail(screening, f"{len(hits)} screening hit(s), e.g. {h['subject_type']} '{h['subject']}' ~ "
                              f"'{h['matched']}' ({h['list']}, score {h['score']:.0%}). Refer to compliance.",
                   ev(d, h.get("field") or "title"))
    else:
        yield ok(screening, f"{len(subjects)} names / vessel / places screened - no hits "
                            "(demo list unless a licensed list is configured).")
