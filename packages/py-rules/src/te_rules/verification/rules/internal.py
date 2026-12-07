"""B. Internal consistency - the document must agree with itself."""
from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal

from te_domain.documents import DocType

from te_rules.verification.framework import PackContext, Sev, VDoc, VResult, ev, fail, na, ok, raw, val, vrule
from te_rules.verification.words import words_to_amount

CAT = "Internal consistency"
INVOICES = (DocType.COMMERCIAL_INVOICE, DocType.PROFORMA_INVOICE)
CENT = Decimal("0.01")


@vrule("VR-011", "Line amounts = quantity x unit price", category=CAT, severity=Sev.MAJOR, applies_to=INVOICES,
       description="Every invoice line must compute: quantity multiplied by unit price equals the line amount.")
def line_math(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    items = getattr(d.model, "line_items", [])
    if not items:
        yield na(line_math, "No line items extracted.")
        return
    bad = []
    for i, li in enumerate(items):
        q, p, a = li.quantity.value, li.unit_price.value, li.amount.value
        if None not in (q, p, a) and abs(q * p - a) > CENT:
            bad.append((i, q, p, a))
    if bad:
        i, q, p, a = bad[0]
        yield fail(line_math, f"{len(bad)} line(s) don't compute, e.g. line {i + 1}: {q} x {p} = {q * p:,.2f}, "
                              f"document shows {a:,.2f}.", ev(d, f"line_items[{i}].amount", items[i].amount))
    else:
        yield ok(line_math, f"All {len(items)} lines compute correctly.")


@vrule("VR-012", "Line items add up to the total", category=CAT, severity=Sev.MAJOR, applies_to=INVOICES,
       description="The sum of the line amounts must equal the invoice total.")
def line_total(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    items = [li.amount.value for li in getattr(d.model, "line_items", []) if li.amount.value is not None]
    total = val(d, "total_amount")
    if not items or total is None:
        yield na(line_total, "Line amounts or total not available.")
        return
    s = sum(items, Decimal(0))
    if abs(s - total) > CENT:
        yield fail(line_total, f"Lines add up to {s:,.2f} but the total shows {total:,.2f}.", ev(d, "total_amount"))
    else:
        yield ok(line_total, f"Lines add up to the total {total:,.2f}.", ev(d, "total_amount"))


@vrule("VR-014", "Amount in words = amount in figures", category=CAT, severity=Sev.MAJOR,
       applies_to=(*INVOICES, DocType.INSURANCE_DOCUMENT, DocType.DRAFT_BILL_OF_EXCHANGE),
       refs=["ISBP821 B14"],
       description="Where an amount is written in words and in figures, both must state the same amount.")
def words_figures(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    words = raw(d, "amount_in_words")
    figures = val(d, "total_amount") or val(d, "insured_amount") or val(d, "amount")
    if not words or figures is None:
        yield na(words_figures, "Amount in words not printed / not extracted.")
        return
    w = words_to_amount(words)
    if w is None:
        yield fail(words_figures, f"Could not read the amount in words: '{words}'.", ev(d, "amount_in_words"),
                   severity=Sev.MINOR)
    elif abs(w - figures) > CENT:
        yield fail(words_figures, f"Words say {w:,.2f}, figures say {figures:,.2f}.", ev(d, "amount_in_words"))
    else:
        yield ok(words_figures, f"Words and figures agree ({figures:,.2f}).", ev(d, "amount_in_words"))


@vrule("VR-015", "Net weight not more than gross weight", category=CAT, severity=Sev.MAJOR,
       applies_to=(DocType.COMMERCIAL_INVOICE, DocType.PACKING_LIST, DocType.INSPECTION_CERTIFICATE,
                   DocType.WEIGHT_LIST),
       description="Net weight can never exceed gross weight.")
def net_gross(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    n, g = val(d, "net_weight"), val(d, "gross_weight")
    if n is None or g is None:
        yield na(net_gross, "Net and gross weight not both shown.")
    elif n > g:
        yield fail(net_gross, f"Net weight {n:,} exceeds gross weight {g:,}.", ev(d, "net_weight"),
                   ev(d, "gross_weight"))
    else:
        yield ok(net_gross, f"Net {n:,} <= gross {g:,}.", ev(d, "gross_weight"))


@vrule("VR-016", "Validity dates are coherent", category=CAT, severity=Sev.MAJOR,
       applies_to=(DocType.PROFORMA_INVOICE, DocType.IMPORT_PERMIT, DocType.TRADE_LICENCE),
       description="Valid-from / issue date must be before valid-until / expiry date.")
def validity(ctx: PackContext, d: VDoc) -> Iterator[VResult]:
    start = val(d, "valid_from") or val(d, "issue_date")
    end = val(d, "valid_until") or val(d, "expiry_date")
    end_field = "valid_until" if val(d, "valid_until") else "expiry_date"
    if start is None or end is None:
        yield na(validity, "Validity dates not both available.")
    elif end <= start:
        yield fail(validity, f"Validity ends {end:%d-%b-%Y}, not after it starts {start:%d-%b-%Y}.",
                   ev(d, end_field))
    else:
        yield ok(validity, f"Valid {start:%d-%b-%Y} to {end:%d-%b-%Y}.", ev(d, end_field))
