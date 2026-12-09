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
        assert [x.outcome for x in r] == [Outcome.FAIL] and word in r[0].message.lower(), (word, r[0].message)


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


# ---------------------------------------------------------------- 5. 46A items of LC_06 mapped to document types
def test_lc06_items_map_to_document_types():
    from te_rules.verification.rules.credit import required_docs
    ctx = PackContext(docs=[mt700_doc(LC06)], today=date(2026, 12, 8))
    types = [r.doc_type for r in required_docs(ctx)]
    assert types == [DocType.COMMERCIAL_INVOICE, DocType.BILL_OF_LADING, DocType.PACKING_LIST,  # packing AND weight list
                     DocType.INSPECTION_CERTIFICATE, DocType.CERTIFICATE_OF_ORIGIN,  # mill test certificate
                     DocType.INSURANCE_DOCUMENT, DocType.BENEFICIARY_CERTIFICATE, DocType.DRAFT_BILL_OF_EXCHANGE]


def test_manufacturer_issued_mill_test_certificate_is_accepted():
    from te_domain.documents import InspectionCertificate
    mtc = VDoc(id="mtc", filename="mtc.pdf", doc_type=DocType.INSPECTION_CERTIFICATE, sha256="m",
               model=InspectionCertificate(document_number=E("GCA/MTC/2026/0412"), issuer_name=E("GULF CREST ALUMINIUM FZE"),
                                           lc_number_reference=E(LC_NO), conclusion=E("CONFORMS TO GRADE P1020A")),
               text="MILL TEST CERTIFICATE\nCONFORMS TO GRADE P1020A")
    r = results(run(mtc), "mtc", "VR-054")
    assert [x.outcome for x in r] == [Outcome.PASS] and "the beneficiary" in r[0].message, r[0].message
    # the same certificate against a credit asking for an independent inspection agency still fails
    lc = LC06.replace("+MILL TEST CERTIFICATE ISSUED BY THE MANUFACTURER",
                      "+INSPECTION CERTIFICATE ISSUED BY AN INDEPENDENT INSPECTION AGENCY")
    assert results(run(mtc, lc_text=lc), "mtc", "VR-054")[0].outcome == Outcome.FAIL


# ---------------------------------------------------------------- 6. planted errors missed in pack LC_01_Errors
def test_foul_clause_in_remarks_makes_the_bl_unclean():
    remark = "3 CRATES (NOS. 22, 23 AND 41) STOVE IN, CONTENTS PARTLY EXPOSED"
    b = bl(clauses=E(remark))
    b.text += f"REMARKS: {remark}\n"
    r = results(run(b), "bl", "VR-047")
    assert r[0].outcome == Outcome.FAIL and "STOVE IN" in r[0].message, r[0].message
    # printed carriage terms and negations are not clauses
    c = bl()
    c.text += ("THE CARRIER IS NOT LIABLE FOR GOODS DAMAGED BY INHERENT VICE\nNO VISIBLE DAMAGE TO PACKAGES\n"
               "RECEIVED IN APPARENT GOOD ORDER AND CONDITION UNLESS OTHERWISE STATED, NOT DAMAGED\n")
    assert results(run(c), "bl", "VR-047")[0].outcome == Outcome.PASS


def test_certificate_dated_after_the_bl_date_fails_when_credit_says_not_later_than_bl_date():
    from te_domain.documents import InspectionCertificate
    lc = LC06.replace("+MILL TEST CERTIFICATE ISSUED BY THE MANUFACTURER SHOWING THE\nCHEMICAL COMPOSITION OF EACH "
                      "CAST NUMBER.", "+WEIGHT AND QUALITY INSPECTION CERTIFICATE ISSUED BY AN\nINDEPENDENT INSPECTION "
                      "AGENCY, DATED NOT LATER THAN THE BILL OF\nLADING DATE.")
    assert lc != LC06

    def cert(day):
        return VDoc(id="insp", filename="insp.pdf", doc_type=DocType.INSPECTION_CERTIFICATE, sha256="i" + str(day),
                    model=InspectionCertificate(document_number=E("CSI/WQ/0455"), lc_number_reference=E(LC_NO),
                                                issuer_name=E("COROMANDEL SURVEY & INSPECTION SERVICES PVT LTD"),
                                                issue_date=E(f"{day:02d} DECEMBER 2026", date(2026, 12, day)),
                                                conclusion=E("GOODS CONFORM")),
                    text="WEIGHT AND QUALITY INSPECTION CERTIFICATE\nGOODS CONFORM")
    late = results(run(bl(), cert(6), lc_text=lc), "insp", "VR-071")
    assert [x.outcome for x in late] == [Outcome.FAIL], [x.message for x in late]
    assert results(run(bl(), cert(4), lc_text=lc), "insp", "VR-071")[0].outcome == Outcome.PASS


def test_weight_mismatch_is_blamed_on_the_odd_document_only():
    from te_domain.documents import PackingList
    pl = VDoc(id="pl", filename="pl.pdf", doc_type=DocType.PACKING_LIST, sha256="p", text="PACKING LIST",
              model=PackingList(document_number=E("PL-1"), lc_number_reference=E(LC_NO),
                                gross_weight=E("500,630", D(500630))))  # digits swapped
    ins = bl("bl2", sha="b2", document_number=E("OTHER-B/L"))  # a second document showing the right weight
    v = run(bl(), ins, pl)
    assert results(v, "pl", "VR-060")[0].outcome == Outcome.FAIL
    for doc_id in ("bl", "bl2"):
        r = results(v, doc_id, "VR-060")[0]
        assert r.outcome == Outcome.PASS and "pl.pdf shows 500,630" in r.message, r.message
    # two documents that disagree with nothing to break the tie are both reported
    v = run(bl(), pl)
    assert results(v, "pl", "VR-060")[0].outcome == results(v, "bl", "VR-060")[0].outcome == Outcome.FAIL


def test_each_draft_problem_is_its_own_finding():
    d = draft(drawee=E("SHRIDHAR ALLOYS AND EXTRUSIONS LTD"), amount=E("1,400,000.00", D("1400000.00")))
    msgs = [x.message for x in results(run(d), "draft", "VR-055")]
    assert len(msgs) == 2 and any(m.startswith("Drawn on the applicant") and "GULF MERIDIAN BANK PJSC" in m
                                  for m in msgs) and any(m.startswith("Amount") for m in msgs), msgs


# ---------------------------------------------------------------- 7. unplanted findings in pack LC_01_Errors
def _cert(doc_id, title, day, issuer="COROMANDEL SURVEY AND INSPECTION SERVICES PVT LTD"):
    from te_domain.documents import InspectionCertificate
    return VDoc(id=doc_id, filename=f"{doc_id}.pdf", doc_type=DocType.INSPECTION_CERTIFICATE, sha256=doc_id,
                model=InspectionCertificate(document_number=E(doc_id.upper()), lc_number_reference=E(LC_NO),
                                            issuer_name=E(issuer), conclusion=E("GOODS CONFORM"),
                                            issue_date=E(f"{day:02d} DECEMBER 2026", date(2026, 12, day))),
                text=f"{title}\nGOODS CONFORM\n")


LC_TWO_CERTS = LC06.replace(
    "+MILL TEST CERTIFICATE ISSUED BY THE MANUFACTURER SHOWING THE\nCHEMICAL COMPOSITION OF EACH CAST NUMBER.",
    "+WEIGHT AND QUALITY INSPECTION CERTIFICATE ISSUED BY AN\nINDEPENDENT INSPECTION AGENCY, DATED NOT LATER THAN THE "
    "BILL OF\nLADING DATE.\n+FUMIGATION CERTIFICATE FOR THE WOODEN CRATES ISSUED BY AN\nAPPROVED FUMIGATION AGENCY, "
    "CERTIFYING ISPM 15 TREATMENT.")


def test_fumigation_certificate_is_matched_to_its_own_item():
    from te_rules.verification.rules.credit import required_docs
    assert LC_TWO_CERTS != LC06
    ctx = PackContext(docs=[mt700_doc(LC_TWO_CERTS)], today=date(2026, 12, 8))
    assert [r.doc_type for r in required_docs(ctx)].count(DocType.INSPECTION_CERTIFICATE) == 2
    qual = _cert("qual", "WEIGHT AND QUALITY INSPECTION CERTIFICATE", 3)
    fum = _cert("fum", "FUMIGATION CERTIFICATE", 6, "SOUTHERN PEST CONTROL AND FUMIGATION SERVICES")
    v = run(bl(), qual, fum, lc_text=LC_TWO_CERTS)
    lc_msgs = [r.message for r in results(v, "mt700", "VR-056")]
    assert not any("Could not match" in m for m in lc_msgs), lc_msgs
    missing = next(m for m in lc_msgs if m.startswith("Not presented"))  # invoice etc. are not in this small pack
    assert "Fumigation" not in missing and "Weight and quality" not in missing, missing
    # the fumigation certificate is not held to the inspection certificate's 'dated not later than the B/L' term
    assert results(v, "fum", "VR-071")[0].outcome == Outcome.NA
    assert results(v, "qual", "VR-071")[0].outcome == Outcome.PASS
    # an inspection certificate alone does not answer the fumigation item
    v = run(bl(), qual, lc_text=LC_TWO_CERTS)
    missing = [r.message for r in results(v, "mt700", "VR-056") if r.outcome == Outcome.FAIL]
    assert missing and "Fumigation certificate" in missing[0] and "Weight and quality" not in missing[0], missing


def test_sample_marking_is_reported_but_sample_basis_is_not():
    d = draft(signed=E("Ahmed Al Mansoori", True))
    d.text += "SAMPLE - NOT VALID FOR PRESENTATION\nSAMPLE ONLY\n"
    assert results(run(d), "draft", "VR-002")[0].outcome == Outcome.WARN
    c = _cert("insp", "INSPECTION CERTIFICATE", 3)
    c.text += "Quality: goods inspected on a sample basis CONFORM to the proforma invoice.\n"
    assert results(run(c), "insp", "VR-002")[0].outcome == Outcome.PASS


def test_co_form_and_insurance_basis_messages_say_what_is_wrong():
    from te_domain.documents import CertificateOfOrigin, InsuranceDocument
    co = VDoc(id="co", filename="co.pdf", doc_type=DocType.CERTIFICATE_OF_ORIGIN, sha256="co",
              model=CertificateOfOrigin(document_number=E("COO-1"), lc_number_reference=E(LC_NO),
                                        country_of_origin=E("UNITED ARAB EMIRATES"), issuer_name=E("DUBAI CHAMBER")),
              text="CERTIFICATE OF ORIGIN\nNON-PREFERENTIAL\nCOUNTRY OF ORIGIN: UNITED ARAB EMIRATES\n")
    msg = next(r.message for r in results(run(co), "co", "VR-053") if r.outcome == Outcome.FAIL)
    assert "Not the CEPA certificate the credit requires" in msg, msg
    ins = VDoc(id="ins", filename="ins.pdf", doc_type=DocType.INSURANCE_DOCUMENT, sha256="ins",
               model=InsuranceDocument(document_number=E("POL-1"), lc_number_reference=E(LC_NO), currency=E("USD", "USD"),
                                       insured_amount=E("1,390,860.45", D("1390860.45"))),
               text="MARINE INSURANCE CERTIFICATE\nCIF VALUE: USD 1,324,629.00\n")
    msg = results(run(draft(), ins), "ins", "VR-050")[0].message  # no invoice: 28(f)(ii) on the draft
    assert "UCP 600 28(f)(ii)" in msg and "the draft 1,324,629.00" in msg, msg
