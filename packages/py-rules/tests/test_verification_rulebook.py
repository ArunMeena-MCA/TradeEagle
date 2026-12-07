"""Golden tests for the verification rulebook on the 'LC Docs' sample pack."""
import re
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from pack_fixture import D, E, awb_doc, build_pack, ctx_for
from te_rules.verification import Outcome, rulebook, run_pack


def failing(verdicts, doc_id):
    return {r.rule_id for r in verdicts[doc_id].results if r.outcome in (Outcome.FAIL, Outcome.WARN)
            and r.severity.value in ("critical", "major")}


def test_rulebook_size_and_metadata():
    rb = rulebook()
    assert 55 <= len(rb) <= 80
    assert all(r["description"] and r["title"] for r in rb)


def test_clean_pack_is_all_verified():
    verdicts = run_pack(ctx_for(build_pack()))
    problems = {k: [(r.rule_id, r.message) for r in v.results if r.outcome in (Outcome.FAIL, Outcome.WARN)
                    and r.severity.value in ("critical", "major")] for k, v in verdicts.items()}
    assert all(v.status == "verified" for v in verdicts.values()), problems
    # every document has positive evidence (passed checks) and manual guidance
    assert all(v.counts["passed"] >= 4 for v in verdicts.values())
    assert all(v.counts["manual"] >= 1 for v in verdicts.values())
    assert verdicts["invoice"].score == 1.0


def test_specimen_marks_fail_outside_training_mode():
    verdicts = run_pack(ctx_for(build_pack(), training_mode=False))
    assert "VR-002" in failing(verdicts, "invoice")  # "SAMPLE DOCUMENT ... NOT A VALID LEGAL ... DOCUMENT"
    assert verdicts["invoice"].status == "suspicious"


def mutate(doc_key, **fields):
    docs = build_pack()
    m = docs[doc_key].model
    for k, v in fields.items():
        setattr(m, k, v)
    return docs


@pytest.mark.parametrize("doc,fields,rule", [
    ("invoice", {"total_amount": E("29,500.00", D("29500.00"))}, "VR-041"),          # overdrawn
    ("invoice", {"total_amount": E("29,500.00", D("29500.00"))}, "VR-012"),          # lines don't add up
    ("invoice", {"amount_in_words": E("US Dollars Twenty-Six Thousand Only")}, "VR-014"),
    ("invoice", {"buyer_name": E("Desert Rose Trading FZE")}, "VR-040"),
    ("invoice", {"incoterm": E("FOB")}, "VR-043"),
    ("insurance", {"insured_amount": E("28,000.00", D("28000.00"))}, "VR-050"),      # only 100 %
    ("insurance", {"issue_date": E("22-Dec-2026", date(2026, 12, 22))}, "VR-051"),   # dated after shipment
    ("bl", {"on_board_date": E("20-Jan-2027", date(2027, 1, 20))}, "VR-044"),       # late shipment
    ("bl", {"port_of_discharge": E("Port Rashid, Dubai")}, "VR-045"),
    ("bl", {"consignee": E("TO ORDER")}, "VR-046"),
    ("bl", {"gross_weight": E("4,980", D(4980))}, "VR-060"),                         # weight conflict
    ("packing", {"container_number": E("ABCU7654321")}, "VR-061"),
    ("co", {"country_of_origin": E("CHINA")}, "VR-053"),
    ("inspection", {"issuer_name": E("Riya Handicrafts Private Limited")}, "VR-054"),
    ("draft", {"amount": E("27,000.00", D("27000.00"))}, "VR-055"),
    ("licence", {"expiry_date": E("31-Oct-2026", date(2026, 10, 31))}, "VR-027"),
    ("permit", {"max_value": E("20,000.00", D("20000.00"))}, "VR-030"),
    ("resolution", {"max_amount": E("25,000.00", D("25000.00"))}, "VR-033"),
    ("lc", {"signatories": E("Ahmed Al Farsi; Omar Khalid")}, "VR-034"),
    ("pi", {"total_amount": E("26,000.00", D("26000.00"))}, "VR-023"),
    ("invoice", {"lc_number_reference": E("ILC-2026-000999")}, "VR-061"),
])
def test_injected_defect_is_caught(doc, fields, rule):
    docs = mutate(doc, **fields)
    if rule == "VR-061" and "lc_number_reference" in fields:  # wrong LC number is printed in the text too
        docs[doc].text = docs[doc].text.replace("ILC-2026-000101", "ILC-2026-000999")
        rule = "VR-010"
    verdicts = run_pack(ctx_for(docs))
    assert rule in failing(verdicts, doc), [(r.rule_id, r.outcome, r.message) for r in verdicts[doc].results
                                            if r.outcome != Outcome.PASS]
    assert verdicts[doc].status == "suspicious"
    hit = next(r for r in verdicts[doc].results if r.rule_id == rule and r.outcome != Outcome.PASS)
    assert hit.message and hit.evidence, "every failure explains itself with evidence"


def test_air_waybill_not_acceptable_for_sea_credit():
    docs = build_pack()
    docs["awb"] = awb_doc()
    verdicts = run_pack(ctx_for(docs))
    assert "VR-048" in failing(verdicts, "awb")


def test_future_dated_documents_flagged_outside_training_mode():
    verdicts = run_pack(ctx_for(build_pack(), today=date(2026, 11, 30), training_mode=False))
    assert "VR-009" in failing(verdicts, "invoice")


def test_screening_hit_makes_document_suspicious():
    hit = {"subject_type": "party", "subject": "x", "matched": "y", "list": "DEMO", "score": 0.97, "field": "shipper"}
    verdicts = run_pack(ctx_for(build_pack(), screening=lambda subjects: [hit] if subjects else []))
    assert "VR-063" in failing(verdicts, "bl")


def test_missing_reference_makes_checks_not_applicable_not_failed():
    docs = build_pack()
    del docs["lc"]
    verdicts = run_pack(ctx_for(docs))
    na = [r for r in verdicts["invoice"].results if r.rule_id == "VR-041"]
    assert na and na[0].outcome == Outcome.NA
    assert Decimal(1) >= Decimal(str(verdicts["invoice"].score or 0))


# ---------------------------------------------------------------- UCP 600 / ISBP 745 list (VR-049 ... VR-072)
def outcome(verdicts, doc_id, rule):
    return [r for r in verdicts[doc_id].results if r.rule_id == rule]


@pytest.mark.parametrize("doc,fields,rule", [
    ("invoice", {"total_quantity": E("400", D(400))}, "VR-068"),                       # 330 pieces, no tolerance
    ("invoice", {"total_quantity": E("200", D(200))}, "VR-069"),                       # partial, prohibited
    ("invoice", {"country_of_origin": E("China")}, "VR-064"),                          # origin conflicts with LC
    ("invoice", {"title": E("PROFORMA INVOICE")}, "VR-065"),                           # ISBP C1
    ("insurance", {"voyage_to": E("Port Rashid, Dubai")}, "VR-067"),                   # route not covered
    ("insurance", {"title": E("COVER NOTE")}, "VR-067"),                               # 28(c)
    ("inspection", {"issue_date": E("22-Dec-2026", date(2026, 12, 22))}, "VR-071"),    # "dated before shipment"
    ("co", {"consignee": E("Riya Handicrafts Private Limited")}, "VR-072"),            # ISBP L5
])
def test_ucp_isbp_defect_is_caught(doc, fields, rule):
    docs = mutate(doc, **fields)
    if "title" in fields:  # the title is also printed on the page
        docs[doc].text = fields["title"].raw + "\n" + docs[doc].text
    verdicts = run_pack(ctx_for(docs))
    assert rule in failing(verdicts, doc), [(r.rule_id, r.outcome, r.message) for r in verdicts[doc].results
                                            if r.outcome != Outcome.PASS]


def test_missing_stipulated_document_is_reported_on_the_lc():
    docs = build_pack()
    del docs["insurance"]
    verdicts = run_pack(ctx_for(docs))
    r = next(r for r in outcome(verdicts, "lc", "VR-056") if r.outcome == Outcome.FAIL)
    assert "item 5" in r.message and "insurance" in r.message.lower()


def test_unstipulated_document_is_disregarded_not_failed():
    docs = build_pack()
    docs["awb"] = awb_doc()
    verdicts = run_pack(ctx_for(docs))
    notes = [r for r in outcome(verdicts, "lc", "VR-056") if r.outcome == Outcome.WARN]
    assert notes and notes[0].severity.value == "info" and "14(g)" in notes[0].message


def test_pre_issuance_pack_does_not_demand_shipment_documents():
    docs = {k: v for k, v in build_pack().items() if k in ("lc", "pi", "permit", "licence", "resolution")}
    verdicts = run_pack(ctx_for(docs))
    assert outcome(verdicts, "lc", "VR-056")[0].outcome == Outcome.NA
    assert verdicts["lc"].status == "verified"


def test_copy_bill_of_lading_needs_originals():
    docs = build_pack()
    docs["bl"].text = "NON-NEGOTIABLE COPY\n" + docs["bl"].text
    verdicts = run_pack(ctx_for(docs))
    assert "VR-057" in failing(verdicts, "bl")
    assert "VR-002" not in failing(verdicts, "bl")  # a copy is not a specimen
    # if the credit asks only for a copy, the copy is fine and Art. 20 is not applied to it (ISBP 745 A6)
    docs["lc"].text = docs["lc"].text.replace("Full set (3/3 originals) of clean on board ocean bills of lading",
                                              "Copy of ocean bill of lading")
    verdicts = run_pack(ctx_for(docs))
    assert "VR-057" not in failing(verdicts, "bl") and "VR-047" not in failing(verdicts, "bl")
    assert outcome(verdicts, "bl", "VR-047")[0].outcome == Outcome.NA


def test_presentation_deadline_and_weekend_extension():
    # shipment 20-Dec-2026 + 21 days = Sun 10-Jan-2027 -> moves to Mon 11-Jan (UCP 600 29(a))
    on_monday = mutate("draft", issue_date=E("11-Jan-2027", date(2027, 1, 11)))
    v = run_pack(ctx_for(on_monday))
    assert "VR-049" not in failing(v, "lc")
    assert any("29(a)" in r.message for r in outcome(v, "lc", "VR-049"))
    late = mutate("draft", issue_date=E("12-Jan-2027", date(2027, 1, 12)))
    assert "VR-049" in failing(run_pack(ctx_for(late)), "lc")


def test_examination_deadline_five_banking_days():
    # received Thu 24-Dec-2026 -> 5 banking days following, skipping the weekend = Thu 31-Dec-2026
    v = run_pack(ctx_for(build_pack(), presented_on=date(2026, 12, 24), today=date(2026, 12, 28)))
    r = outcome(v, "lc", "VR-059")
    assert r and r[0].outcome == Outcome.MANUAL and "31-Dec-2026" in r[0].message and "3 banking day" in r[0].message
    late = run_pack(ctx_for(build_pack(), presented_on=date(2026, 12, 24), today=date(2027, 1, 5)))
    assert outcome(late, "lc", "VR-059")[0].outcome == Outcome.WARN
    assert not outcome(late, "invoice", "VR-059")  # reported once per pack


def test_about_quantity_allows_ten_percent():
    docs = mutate("invoice", total_quantity=E("355", D(355)))
    docs["lc"].text = docs["lc"].text.replace("(330 pieces", "(about 330 pieces")
    assert "VR-068" not in failing(run_pack(ctx_for(docs)), "invoice")


def test_isbp_permitted_variations_do_not_fail():
    docs = build_pack()
    # unsigned invoice: no signature needed unless the credit asks for a signed one (UCP 600 18(a)(iv))
    docs["invoice"].model.signed = E(None)
    docs["invoice"].model.signatory_name = E(None)
    docs["invoice"].text = re.sub(r"(?i)authori[sz]ed signatory|signature", "", docs["invoice"].text)
    signed_lc = docs["lc"].text
    docs["lc"].text = signed_lc.replace("Signed commercial invoice", "Commercial invoice")
    assert docs["lc"].text != signed_lc
    # third-party shipper, credit silent on third-party documents (UCP 600 14(k))
    docs["bl"].model.shipper = E("Chennai Export Agents Pvt Ltd")
    docs["lc"].text = docs["lc"].text.replace("Third-party documents are not acceptable except the certificate of "
                                              "origin and inspection certificate.", "")
    # abbreviation of the beneficiary's name on the certificate of origin (ISBP 745 A1, L6)
    docs["co"].model.exporter = E("Riya Handicrafts Pvt. Ltd.")
    v = run_pack(ctx_for(docs))
    assert outcome(v, "invoice", "VR-006")[0].outcome == Outcome.NA
    assert "VR-062" not in failing(v, "bl")
    assert "14(k)" in outcome(v, "bl", "VR-062")[0].message
    assert v["co"].status == "verified", failing(v, "co")
    # ... but when the credit asks for a signed invoice, an unsigned one fails
    docs["lc"].text = signed_lc
    assert "VR-006" in failing(run_pack(ctx_for(docs)), "invoice")


def test_transferable_credit_routes_other_issuer_to_examiner():
    docs = mutate("invoice", seller_name=E("Coromandel Crafts Exports"))
    assert "VR-040" in failing(run_pack(ctx_for(docs)), "invoice")
    docs["lc"].text = docs["lc"].text.replace("IRREVOCABLE\nAVAILABLE", "IRREVOCABLE TRANSFERABLE\nAVAILABLE")
    v = run_pack(ctx_for(docs))
    assert "VR-040" not in failing(v, "invoice")
    assert any(r.outcome == Outcome.MANUAL and "transferable" in r.message for r in outcome(v, "invoice", "VR-040"))


def test_abbreviations_are_equivalent():
    from te_rules.matching import same_party

    assert same_party("ABC Intl Trdg Co.", "ABC International Trading Company")
    assert same_party("Sharma Bros & Sons Pvt Ltd", "Sharma Brothers and Sons Private Limited")
