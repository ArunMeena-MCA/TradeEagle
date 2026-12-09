"""Regression tests for discrepancies the rulebook missed in the LC_06 to LC_10 error packs (credits in LCs/): data the
credit asks a document to show, who issues it and where, beneficiary-certificate wording and timing, the 44D shipment
window, ports, consignee branch, on-deck shipment, and data that must agree across documents.

Each test has a failing document and, where the rule could over-fire, the compliant one that must pass."""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from pack_fixture import D, E, mt700_doc
from te_domain.documents import DocType, LineItem, model_for
from te_rules.verification import Outcome, PackContext, VDoc, run_pack

LCS = Path(__file__).resolve().parents[3] / "LCs"
LC = {n: (LCS / f"01_LC_{n}.txt").read_text(encoding="utf-8") for n in ("06", "07", "08", "09", "10")}


def doc(doc_id, doc_type, text, **fields) -> VDoc:
    model = model_for(doc_type)(**fields)
    return VDoc(id=doc_id, filename=f"{doc_id}.pdf", doc_type=doc_type, model=model, text=text, sha256=doc_id)


def check(lc, rule, target, *others, today=date(2027, 2, 10)):
    """Outcomes and messages of one rule on the target document."""
    ctx = PackContext(docs=[mt700_doc(LC[lc]), target, *others], today=today, training_mode=True)
    res = [r for r in run_pack(ctx, [rule])[target.id].results if r.rule_id == rule]
    return [r.outcome for r in res], " ".join(r.message for r in res)


def bl(text, **kw) -> VDoc:
    return doc("bl", DocType.BILL_OF_LADING, text, **kw)


# ---------------------------------------------------------------- VR-073 data the credit asks for
def test_invoice_without_the_gstin_the_credit_asks_for_fails():
    inv = doc("inv", DocType.COMMERCIAL_INVOICE, "COMMERCIAL INVOICE\nIEC: AAKCS4827M\nHS CODE 7601.10\nCIF NHAVA SHEVA")
    outs, msg = check("06", "VR-073", inv)
    assert Outcome.FAIL in outs and "GSTIN" in msg
    inv.text += "\nGSTIN: 27AAKCS4827M1ZQ"
    assert check("06", "VR-073", inv)[0] == [Outcome.PASS]


def test_lot_numbers_need_a_lot_number_not_just_the_word():
    pl = doc("pl", DocType.PACKING_LIST, "PACKING LIST\nCONTAINER-WISE BAGS, LOTS AND WEIGHTS\nMV KUTCH PRIDE")
    assert Outcome.FAIL in check("07", "VR-073", pl)[0]
    pl.text += "\nLOT NO.\nAPF-2611-L05"
    assert Outcome.FAIL not in check("07", "VR-073", pl)[0]


def test_warranty_period_and_estimated_weights():
    w = doc("w", DocType.BENEFICIARY_CERTIFICATE, "MANUFACTURER'S WARRANTY CERTIFICATE\nFOR A PERIOD OF TWELVE (12) "
                                                 "MONTHS FROM THE DATE OF SHIPMENT")
    assert Outcome.FAIL in check("09", "VR-073", w)[0]
    w.text = "MANUFACTURER'S WARRANTY CERTIFICATE\nFOR A PERIOD OF\nTWENTY-FOUR (24) MONTHS FROM COMMISSIONING"
    assert Outcome.FAIL not in check("09", "VR-073", w)[0]
    pl = doc("pl", DocType.PACKING_LIST, "PACKING AND WEIGHT LIST\nWEIGHBRIDGE SLIP NO.\nESTIMATE\nOGLU 221840-9")
    outs, msg = check("10", "VR-073", pl)
    assert Outcome.FAIL in outs and "estimated" in msg


def test_bl_without_seal_numbers_fails_when_the_credit_asks_for_them():
    outs, msg = check("10", "VR-073", bl("OCEAN BILL OF LADING\nCONTAINERS\nOGLU 221840-9\nMV SAJAA TRADER"))
    assert Outcome.FAIL in outs and "seal" in msg


# ---------------------------------------------------------------- VR-074 issuer and place
def test_certificate_the_credit_wants_from_the_manufacturer_is_not_from_a_laboratory():
    coa = doc("coa", DocType.INSPECTION_CERTIFICATE, "CERTIFICATE OF ANALYSIS",
              issuer_name=E("GULF POLYMER TESTING LABORATORIES LLC"))
    assert Outcome.FAIL in check("07", "VR-074", coa)[0]
    coa = doc("coa", DocType.INSPECTION_CERTIFICATE, "CERTIFICATE OF ANALYSIS", issuer_name=E("ARABIAN POLYMERS FZE"))
    assert check("07", "VR-074", coa)[0] == [Outcome.PASS]


def test_same_agency_and_survey_at_the_loading_port():
    psic = doc("psic", DocType.INSPECTION_CERTIFICATE, "PRE-SHIPMENT INSPECTION CERTIFICATE",
               issuer_name=E("EMIRATES SCRAP INSPECTION SERVICES LLC"))
    rad = doc("rad", DocType.INSPECTION_CERTIFICATE, "RADIATION CERTIFICATE",
              issuer_name=E("GULF RADIATION MONITORING SERVICES FZE"))
    assert Outcome.FAIL in check("10", "VR-074", rad, psic)[0]
    w = doc("w", DocType.WEIGHT_LIST, "CERTIFICATE OF WEIGHT\nPLACE OF SURVEY\nMV GULF SULPHUR STAR\nPARADIP PORT, "
                                      "ODISHA, INDIA", issuer_name=E("MERIDIAN MARINE SURVEYORS LLC"))
    assert Outcome.FAIL in check("08", "VR-074", w)[0]
    w.text = w.text.replace("PARADIP PORT, ODISHA, INDIA", "RUWAIS PORT, ABU DHABI, UAE")
    assert Outcome.FAIL not in check("08", "VR-074", w)[0]


# ---------------------------------------------------------------- VR-075 beneficiary's certificate
def test_beneficiary_certificate_promising_a_future_action_fails():
    bc = doc("bc", DocType.BENEFICIARY_CERTIFICATE, "BENEFICIARY'S CERTIFICATE\nWE CERTIFY THAT ONE SET OF DOCUMENTS "
                                                    "WILL BE SENT TO THE APPLICANT BY COURIER")
    outs, msg = check("06", "VR-075", bc)
    assert Outcome.FAIL in outs and "will be sent" in msg


def test_beneficiary_certificate_action_later_than_the_credit_allows_fails():
    ship = bl("BILL OF LADING", on_board_date=E("03 DECEMBER 2026", date(2026, 12, 3)))
    bc = doc("bc", DocType.BENEFICIARY_CERTIFICATE, "BENEFICIARY'S CERTIFICATE\nSHIPMENT DETAILS WERE SENT TO THE "
                                                    "APPLICANT BY E-MAIL\nTO imports@x.example ON 07 DECEMBER 2026")
    outs, msg = check("07", "VR-075", bc, ship)
    assert Outcome.FAIL in outs and "05-Dec-2026" in msg
    bc.text = bc.text.replace("07 DECEMBER", "04 DECEMBER")
    assert check("07", "VR-075", bc, ship)[0] == [Outcome.PASS]


# ---------------------------------------------------------------- shipment rules
def test_shipment_outside_the_44d_period_fails():
    late = bl("BILL OF LADING", on_board_date=E("05 FEBRUARY 2027", date(2027, 2, 5)))
    outs, msg = check("08", "VR-044", late)
    assert Outcome.FAIL in outs and "44D" in msg
    ok = bl("BILL OF LADING", on_board_date=E("14 JANUARY 2027", date(2027, 1, 14)))
    assert check("08", "VR-044", ok)[0] == [Outcome.PASS]


def test_any_port_in_the_uae_excludes_an_omani_port():
    outs, msg = check("10", "VR-045", bl("BILL OF LADING", port_of_loading=E("SOHAR PORT, OMAN"),
                                          port_of_discharge=E("CHENNAI PORT, TAMIL NADU, INDIA")))
    assert Outcome.FAIL in outs and "Uae" in msg
    assert check("10", "VR-045", bl("BILL OF LADING", port_of_loading=E("PORT KHALID, SHARJAH, UAE"),
                                    port_of_discharge=E("CHENNAI PORT, TAMIL NADU, INDIA")))[0] == [Outcome.PASS]


def test_multimodal_document_must_show_the_44a_44b_places():
    mtd = bl("MULTIMODAL TRANSPORT DOCUMENT\nPORT OF LOADING KHOR FAKKAN", port_of_loading=E("KHOR FAKKAN PORT, UAE"),
             port_of_discharge=E("MUNDRA PORT, GUJARAT, INDIA"))
    outs, msg = check("09", "VR-045", mtd)
    assert Outcome.FAIL in outs and "44A" in msg
    mtd = bl("MULTIMODAL TRANSPORT DOCUMENT", place_of_receipt=E("SELLER'S WORKS, INDUSTRIAL AREA 15, SHARJAH"),
             place_of_delivery=E("ICD TUGHLAKABAD, NEW DELHI"), port_of_loading=E("KHOR FAKKAN PORT, SHARJAH, UAE"),
             port_of_discharge=E("MUNDRA PORT, GUJARAT, INDIA"))
    assert check("09", "VR-045", mtd)[0] == [Outcome.PASS]


def test_consignee_bank_at_another_branch_fails():
    outs, msg = check("08", "VR-046", bl("BILL OF LADING",
                                          consignee=E("TO ORDER OF EASTERN GATEWAY BANK LIMITED, MUMBAI")))
    assert Outcome.FAIL in outs and "Kolkata" in msg
    assert Outcome.FAIL not in check("08", "VR-046", bl("BILL OF LADING", consignee=E(
        "TO ORDER OF EASTERN GATEWAY BANK LIMITED, KOLKATA")))[0]


def test_goods_shipped_on_deck_fail_but_liberty_clause_does_not():
    _, msg = check("10", "VR-047", bl("BILL OF LADING\nCONTAINERS SHIPPED ON\nDECK AT SHIPPER'S RISK."))
    assert "on deck" in msg
    _, msg = check("10", "VR-047", bl("BILL OF LADING\nGOODS MAY BE STOWED ON DECK WITHOUT NOTICE"))
    assert "on deck" not in msg


# ---------------------------------------------------------------- consistency
def test_container_not_on_the_bill_of_lading_fails():
    lading = bl("BILL OF LADING\nOGLU 221840-9\nOGLU 221851-7")
    psic = doc("psic", DocType.INSPECTION_CERTIFICATE, "PSIC\nOGLU 221840-9\nOGLU 222094-0")
    outs, msg = check("10", "VR-061", psic, lading)
    assert Outcome.FAIL in outs and "OGLU2220940" in msg


def test_hs_code_spec_ratio_and_unit_price_conflicts():
    co = doc("co", DocType.CERTIFICATE_OF_ORIGIN, "CERTIFICATE OF ORIGIN\nHS CODE 8421.29")
    assert Outcome.FAIL in check("09", "VR-076", co)[0]
    co.text = "CERTIFICATE OF ORIGIN\n8421.21"
    assert check("09", "VR-076", co)[0] == [Outcome.PASS]
    inv = doc("inv", DocType.COMMERCIAL_INVOICE, "HMS 1 AND 2 (70:30)", line_items=[
        LineItem(quantity=E("499.85", D("499.85")), unit=E("MT"), unit_price=E("365.00", D(365)))])
    assert Outcome.FAIL in check("10", "VR-078", inv)[0]
    assert Outcome.FAIL in check("10", "VR-079", inv)[0]
    inv6 = doc("inv", DocType.COMMERCIAL_INVOICE, "ALUMINIUM CONTENT MIN 99.50 PCT")
    assert Outcome.FAIL in check("06", "VR-078", inv6)[0]


def test_certificate_result_below_the_minimum_content_fails():
    coq = doc("coq", DocType.INSPECTION_CERTIFICATE, "CERTIFICATE OF QUALITY\nPurity (dry basis)\nMIN 99.5 PCT\n99.30 PCT")
    assert Outcome.FAIL in check("08", "VR-077", coq)[0]
    coq.text = coq.text.replace("99.30", "99.82")
    assert check("08", "VR-077", coq)[0] == [Outcome.PASS]


def test_forbidden_interest_on_the_invoice_fails():
    inv = doc("inv", DocType.COMMERCIAL_INVOICE, "COMMERCIAL INVOICE\nUSANCE INTEREST 60 DAYS")
    assert Outcome.FAIL in check("07", "VR-080", inv)[0]
    inv.text = "COMMERCIAL INVOICE\nPOLYPROPYLENE HOMOPOLYMER"
    assert check("07", "VR-080", inv)[0] == [Outcome.PASS]


def test_bulk_quantity_must_agree_with_the_bill_of_lading():
    lading = bl("BILL OF LADING\nGRANULAR SULPHUR IN BULK 10,248.350 MT")
    inv = doc("inv", DocType.COMMERCIAL_INVOICE, "COMMERCIAL INVOICE", total_quantity=E("10,284.350", D("10284.350")),
              quantity_unit=E("MT"))
    outs, msg = check("08", "VR-081", inv, lading)
    assert Outcome.FAIL in outs and "10,248.350" in msg
    inv = doc("inv", DocType.COMMERCIAL_INVOICE, "COMMERCIAL INVOICE", total_quantity=E("10,248.350", D("10248.350")),
              quantity_unit=E("MT"))
    assert check("08", "VR-081", inv, lading)[0] == [Outcome.PASS]



def test_a_different_word_in_a_party_name_is_not_a_typo():
    from te_rules.matching import same_party
    assert not same_party("ARABIAN GULF COMMODITIES TRADING LLC", "ARABIAN GULF COMMODITIES DMCC")
    assert same_party("GULF CREST ALUMINUM FZE", "GULF CREST ALUMINIUM FZE")  # misspelling still tolerated
