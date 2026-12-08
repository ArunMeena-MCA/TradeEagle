"""Regression tests for false passes found reviewing pack LC_06 (credit LCs/01_LC_06.txt, B/L + 90-day draft).

1. A printed signature caption was taken as a signature (VR-006) and as 'signed for the carrier' (VR-047).
2. VR-055 passed a draft with nothing compared ("Draft ."), never checked a usance tenor and could not name a
   drawee the credit gives only by BIC.
3. The same document uploaded twice in a pack was not reported, and cross-document checks compared it with itself.
4. A page with no text passed the specimen-marking and extraction-reliability checks.
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from pack_fixture import D, E, mt700_doc
from te_domain.documents import BaseDoc, BillOfLading, DocType, DraftBillOfExchange
from te_rules.verification import Outcome, PackContext, VDoc, run_pack

LC06 = (Path(__file__).resolve().parents[3] / "LCs" / "01_LC_06.txt").read_text(encoding="utf-8")
LC_NO = "DUBL/IM/26/0198"
CAPTION = "FOR GULF CREST ALUMINIUM FZE - AUTHORISED SIGNATORY"
DRAFT_TEXT = (f"BILL OF EXCHANGE\nDRAWN UNDER DOCUMENTARY CREDIT NO.\n{LC_NO} OF DECCAN UNION BANK LIMITED, MUMBAI\n"
              "AT 90 DAYS AFTER BILL OF LADING DATE (04 DECEMBER 2026)\nGULF MERIDIAN BANK PJSC\n"
              f"DRAWER'S AUTHORISED SIGNATURE\n{CAPTION}\n")
BL_TEXT = (f"OCEAN BILL OF LADING\nARABIAN GULF CONTAINER LINE\nLC NO. {LC_NO}.\nSHIPPED ON BOARD DATE\n"
           "04 DECEMBER 2026\nFREIGHT PREPAID\nTHREE (3)\nCarrier / authorised agent signature - simulated\n"
           "FOR ARABIAN GULF CONTAINER LINE, AS CARRIER\n")


def draft(**kw) -> VDoc:
    f = dict(document_number=E("GCA/BOE/2026/0412"), issue_date=E("08 DECEMBER 2026", date(2026, 12, 8)),
             lc_number_reference=E(LC_NO), currency=E("USD", "USD"), amount=E("1,324,629.00", D("1324629.00")),
             tenor=E("AT 90 DAYS AFTER BILL OF LADING DATE (04 DECEMBER 2026)"),
             drawee=E("GULF MERIDIAN BANK PJSC\nTrade Finance Operations, Sheikh Zayed Road\nDubai"),
             drawer=E("GULF CREST ALUMINIUM FZE"), bl_reference=E("AGCL/JEA/261204/80217"), signed=E(CAPTION, True))
    doc_id = kw.pop("_id", "draft")
    f.update(kw)
    return VDoc(id=doc_id, filename="draft.pdf", doc_type=DocType.DRAFT_BILL_OF_EXCHANGE,
                model=DraftBillOfExchange(**f), text=DRAFT_TEXT, sha256="d1")


def bl(doc_id="bl", sha="b1", **kw) -> VDoc:
    f = dict(document_number=E("AGCL/JEA/261204/80217"), issue_date=E("04 DECEMBER 2026", date(2026, 12, 4)),
             lc_number_reference=E(LC_NO), carrier_name=E("ARABIAN GULF CONTAINER LINE"),
             shipper=E("GULF CREST ALUMINIUM FZE"), consignee=E("TO ORDER OF DECCAN UNION BANK LIMITED, MUMBAI"),
             notify_party=E("SHRIDHAR ALLOYS AND EXTRUSIONS LTD, Plot D-45, MIDC Taloja"),
             vessel_name=E("MV GULF HORIZON"), port_of_loading=E("JEBEL ALI PORT, DUBAI, UAE"),
             port_of_discharge=E("JAWAHARLAL NEHRU PORT (NHAVA SHEVA), INDIA"),
             on_board_date=E("04 DECEMBER 2026", date(2026, 12, 4)), freight=E("FREIGHT PREPAID"),
             originals_issued=E("THREE (3)", 3), gross_weight=E("500,360", D(500360)),
             signed=E("Carrier / authorised agent signature - simulated FOR ARABIAN GULF CONTAINER LINE, AS CARRIER", True))
    f.update(kw)
    return VDoc(id=doc_id, filename=f"{doc_id}.pdf", doc_type=DocType.BILL_OF_LADING, model=BillOfLading(**f),
                text=BL_TEXT, sha256=sha)


def run(*docs, lc_text=LC06):
    ctx = PackContext(docs=[mt700_doc(lc_text), *docs], today=date(2026, 12, 8), training_mode=True)
    return run_pack(ctx)


def results(verdicts, doc_id, rule):
    return [r for r in verdicts[doc_id].results if r.rule_id == rule]


# ---------------------------------------------------------------- 1. signatures
def test_printed_signature_caption_is_not_a_signature():
    v = run(draft(), bl())
    for doc_id in ("draft", "bl"):
        outs = [r.outcome for r in results(v, doc_id, "VR-006")]
        assert Outcome.PASS not in outs and outs == [Outcome.MANUAL], (doc_id, outs)
        assert "printed signature block" in results(v, doc_id, "VR-006")[0].message


def test_named_or_digital_signature_still_passes():
    v = run(draft(signed=E("Ahmed Al Mansoori", True)))
    assert Outcome.PASS in [r.outcome for r in results(v, "draft", "VR-006")]
    d = draft(signed=E(None))
    d.text += "Digitally signed by Ahmed Al Mansoori\n"
    assert Outcome.PASS in [r.outcome for r in results(run(d), "draft", "VR-006")]


def test_bl_capacity_is_not_reported_as_a_signature():
    msg = results(run(bl()), "bl", "VR-047")[0].message
    assert "signed for the carrier" not in msg and "capacity" in msg


# ---------------------------------------------------------------- 2. draft (VR-055)
def test_usance_draft_is_fully_checked_against_the_credit():
    r = results(run(draft()), "draft", "VR-055")
    assert [x.outcome for x in r] == [Outcome.PASS], [x.message for x in r]
    msg = r[0].message
    assert "within the credit amount" in msg and "90 days after B/L date" in msg
    assert "drawn on GULF MERIDIAN BANK PJSC" in msg and "marked as drawn under the credit" in msg


def test_wrong_tenor_drawee_or_amount_fails():
    cases = {"tenor": draft(tenor=E("AT SIGHT")),
             "drawn on": draft(drawee=E("DECCAN UNION BANK LIMITED, MUMBAI")),
             "applicant": draft(drawee=E("SHRIDHAR ALLOYS AND EXTRUSIONS LTD")),
             "exceeds": draft(amount=E("1,400,000.00", D("1400000.00")))}  # cap is 1,325,000 + 5 % = 1,391,250
    for word, d in cases.items():
        r = results(run(d), "draft", "VR-055")
        assert [x.outcome for x in r] == [Outcome.FAIL] and word in r[0].message, (word, r[0].message)


def test_draft_with_nothing_comparable_is_not_a_pass():
    lc = LC06.replace("+DRAFTS ARE TO BE DRAWN ON GULF MERIDIAN BANK PJSC, DUBAI, FOR", "+DRAFTS FOR")
    lc = lc.replace(":42C:90 DAYS AFTER BILL OF LADING DATE\n", "")
    d = draft(amount=E(None), currency=E(None))
    d.text = "BILL OF EXCHANGE\nGULF MERIDIAN BANK PJSC\n"
    outs = [x.outcome for x in results(run(d, lc_text=lc), "draft", "VR-055")]
    assert Outcome.PASS not in outs and Outcome.MANUAL in outs, outs


# ---------------------------------------------------------------- 3. duplicates inside a pack
def test_same_document_twice_in_a_pack_is_reported_and_not_self_compared():
    v = run(bl("bl"), bl("bl_scan", sha="b2"), draft())
    for doc_id, twin in (("bl", "bl_scan.pdf"), ("bl_scan", "bl.pdf")):
        r = results(v, doc_id, "VR-005")
        assert [x.outcome for x in r] == [Outcome.WARN] and twin in r[0].message
        assert results(v, doc_id, "VR-060")[0].outcome == Outcome.NA  # only a copy of itself has weights
    assert results(v, "draft", "VR-005")[0].outcome == Outcome.PASS


def test_pages_of_one_file_are_not_duplicates():
    a, b = bl("p1", sha="same"), draft(_id="p2")
    b.sha256, b.page_from = "same", 2
    v = run(a, b)
    assert results(v, "p1", "VR-005")[0].outcome == Outcome.PASS


# ---------------------------------------------------------------- 4. unreadable page
def test_page_without_text_does_not_pass_marking_or_reliability_checks():
    img = VDoc(id="png", filename="scan.png", doc_type=DocType.OTHER, model=BaseDoc(doc_type=DocType.OTHER),
               text="", text_source="scanned", ocr_confidence=0.0)
    v = run(img)
    assert results(v, "png", "VR-002")[0].outcome == Outcome.MANUAL
    assert results(v, "png", "VR-008")[0].outcome == Outcome.NA
    assert results(v, "png", "VR-004")[0].outcome == Outcome.FAIL
