"""SWIFT MT700 text credit: tag parsing and its use as the source of truth for the pack."""
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from pack_fixture import MT700, build_pack, ctx_for, mt700_doc
from te_domain.swift_mt700 import MT700_TAGS, SrcLine, looks_like_mt700, mapping_rows, parse_mt700, spec_for
from te_domain.swift_mt700 import lines_from_text as lines
from te_rules.verification import Outcome, run_pack
from te_rules.verification.rules.credit import required_docs

TEXT = MT700.read_text(encoding="utf-8")


def results(verdicts, doc_id, rule):
    return [r for r in verdicts[doc_id].results if r.rule_id == rule and r.outcome != Outcome.MANUAL]


def test_sample_is_recognised_and_parsed_cleanly():
    assert looks_like_mt700(TEXT)
    c = parse_mt700(lines(TEXT))
    assert c.swift_warnings == []
    assert c.document_number.value == "ILC-2026-000101"
    assert c.issue_date.value == date(2026, 12, 1)
    assert c.expiry_date.value == date(2027, 3, 1) and "CHENNAI" in c.expiry_place.raw
    assert c.currency.value == "USD" and c.amount.value == Decimal("28000.00")
    assert c.sender_bic.value == "GMBPAEADXXX" and c.receiver_bic.value == "MSBLINBBXXX"
    assert c.applicant_name.raw == "AL NOOR HOME DECOR LLC"
    assert c.beneficiary_name.raw == "RIYA HANDICRAFTS PRIVATE LIMITED"
    assert c.beneficiary_account.raw == "/IN00000000000000"
    assert c.latest_shipment_date.value == date(2027, 1, 15)
    assert c.presentation_period_days.value == 21
    assert "45A" in c.swift_tags and "72Z" in c.swift_tags


def test_every_field_carries_source_line_and_box():
    src = [SrcLine(f"p1:l{i}", 1, (10.0, 12.0 * i, 400.0, 12.0 * i + 9), t) for i, t in enumerate(TEXT.splitlines())]
    c = parse_mt700(src)
    assert c.amount.line_keys and c.amount.page_no == 1 and c.amount.bbox is not None and c.amount.confidence == 1.0


def test_plain_prose_is_not_mt700():
    assert not looks_like_mt700("Dear Sir,\nPlease find the invoice attached.\nRegards")


def test_printed_format_with_labels_and_continuation():
    text = "\n".join([
        "27: Sequence of Total: 1/1",
        "40A: Form of Documentary Credit: IRREVOCABLE",
        "20: Documentary Credit Number: LC-XYZ-1",
        "31C: Date of Issue: 261201",
        "31D: Date and Place of Expiry: 270301DUBAI",
        "32B: Currency Code, Amount: EUR1500,50",
        "45A: Description of Goods: ONE PUMP",
        "45B: SPARE PARTS AS PER PI 7",
    ])
    c = parse_mt700(lines(text))
    assert c.document_number.value == "LC-XYZ-1"
    assert c.currency.value == "EUR" and c.amount.value == Decimal("1500.50")
    assert "ONE PUMP" in c.goods_description.raw and "SPARE PARTS" in c.goods_description.raw


def test_bad_date_is_a_warning_not_a_crash():
    c = parse_mt700(lines(TEXT.replace(":31D:270301", ":31D:279901")))
    assert c.expiry_date.value is None
    assert any("31D" in w for w in c.swift_warnings)


def test_mapping_covers_the_tags():
    assert spec_for("41D").tag == "41a" and spec_for("45B").tag == "45A" and spec_for("99") is None
    tags = {t.tag for t in MT700_TAGS}
    assert {"20", "31D", "32B", "45A", "46A", "47A", "48", "50", "59"} <= tags
    assert len(mapping_rows()) == len(MT700_TAGS)


def test_documents_required_read_from_plus_bullets_and_42c_draft():
    docs = required_docs(ctx_for({"mt700": mt700_doc()}))
    assert len(docs) >= 7
    assert any(d.source == "field 42C" for d in docs)


def test_sample_pack_with_mt700_is_all_verified():
    pack = build_pack()
    pack["mt700"] = mt700_doc()
    v = run_pack(ctx_for(pack))
    problems = {k: [(r.rule_id, r.message) for r in x.results if r.outcome in (Outcome.FAIL, Outcome.WARN)
                    and r.severity.value in ("critical", "major")] for k, x in v.items()}
    assert all(x.status == "verified" for x in v.values()), problems
    assert results(v, "mt700", "VR-018")[0].outcome == Outcome.PASS
    assert results(v, "lc", "VR-021")[0].outcome == Outcome.PASS


def test_application_differing_from_mt700_is_flagged():
    pack = build_pack()
    pack["mt700"] = mt700_doc(TEXT.replace(":32B:USD28000,00", ":32B:USD29000,00"))
    v = run_pack(ctx_for(pack))
    r = results(v, "lc", "VR-021")[0]
    assert r.outcome == Outcome.WARN and "amount" in r.message.lower()


def test_mt700_is_the_source_of_truth_for_other_documents():
    pack = build_pack()
    pack["mt700"] = mt700_doc(TEXT.replace(":32B:USD28000,00", ":32B:USD20000,00"))
    v = run_pack(ctx_for(pack))
    assert v["invoice"].status != "verified"


def test_missing_mandatory_tag_and_44c_with_44d_fail():
    no_59 = "\n".join(ln for ln in TEXT.splitlines() if not ln.startswith(":59:"))
    assert results(run_pack(ctx_for({"mt700": mt700_doc(no_59)})), "mt700", "VR-018")[0].outcome == Outcome.FAIL
    both = TEXT.replace(":44C:270115", ":44C:270115\n:44D:JAN 2027")
    r = results(run_pack(ctx_for({"mt700": mt700_doc(both)})), "mt700", "VR-018")[0]
    assert r.outcome == Outcome.FAIL and "44D" in r.message
