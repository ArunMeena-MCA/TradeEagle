"""Regression tests for false findings on clean packs LC_08 (charter party B/L, bulk sulphur) and LC_09 (multimodal
transport, CIP to an inland ICD).

1. VR-047 asked a charter party B/L for a carrier name and 'freight prepaid' though the credit accepts charter party
   B/Ls marked 'freight payable as per charter party' (UCP 600 22).
2. VR-056 did not see the certificate of weight in '+CERTIFICATE OF QUALITY AND CERTIFICATE OF WEIGHT ...', nor the
   multimodal transport document or warranty certificate.
3. VR-068 added 2 units of plant and 2 sets of spares and compared 4 with '2 units'.
4. VR-067 compared the insurance route with the ports (44E/44F) when the credit names 44A/44B.
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from pack_fixture import D, E, mt700_doc
from te_domain.documents import BillOfLading, CommercialInvoice, DocType, InsuranceDocument, LineItem
from te_rules.verification import Outcome, PackContext, VDoc, run_pack
from te_rules.verification.rules.credit import invoice_quantity, required_docs

LCS = Path(__file__).resolve().parents[3] / "LCs"
LC08 = (LCS / "01_LC_08.txt").read_text(encoding="utf-8")
LC09 = (LCS / "01_LC_09.txt").read_text(encoding="utf-8")
CP_TEXT = ("BILL OF LADING\nTO BE USED WITH CHARTER PARTIES\nCHARTER PARTY DATED 22 DECEMBER 2026\n"
           "SHIPPED ON BOARD 14 JANUARY 2027\nTHREE (3)\nSIGNED BY THE MASTER, CAPT. R. IYER\n")


def ctx(lc, *docs):
    return PackContext(docs=[mt700_doc(lc), *docs], today=date(2027, 1, 20), training_mode=True)


def outcomes(lc, doc, rule):
    return [r for r in run_pack(ctx(lc, doc))[doc.id].results if r.rule_id == rule]


def cp_bl(freight="FREIGHT PAYABLE AS PER CHARTER PARTY DATED 22 DECEMBER 2026", text=CP_TEXT) -> VDoc:
    m = BillOfLading(document_number=E("RUW/PRD/01"), issue_date=E("14 JANUARY 2027", date(2027, 1, 14)),
                     on_board_date=E("14 JANUARY 2027", date(2027, 1, 14)), freight=E(freight),
                     originals_issued=E("THREE (3)", 3), signatory_capacity=E("MASTER"),
                     clauses=E("SHIPPED IN APPARENT GOOD ORDER AND CONDITION."))
    return VDoc(id="bl", filename="bl.pdf", doc_type=DocType.BILL_OF_LADING, model=m, text=text, sha256="b")


# ---------------------------------------------------------------- 1. charter party B/L
def test_charter_party_bl_needs_no_carrier_and_freight_as_per_charter_party():
    res = outcomes(LC08, cp_bl(), "VR-047")
    assert [r.outcome for r in res] == [Outcome.PASS], [r.message for r in res]
    assert "charter party" in res[0].message.lower()


def test_charter_party_bl_marked_freight_prepaid_fails():
    res = outcomes(LC08, cp_bl(freight="FREIGHT PREPAID", text=CP_TEXT), "VR-047")
    assert Outcome.FAIL in [r.outcome for r in res]
    assert "as per charter party" in " ".join(r.message for r in res)


def test_liner_bl_still_needs_a_carrier():
    text = "BILL OF LADING\nSHIPPED ON BOARD 14 JANUARY 2027\nTHREE (3)\nAS AGENT FOR THE OWNERS\n"
    res = outcomes(LC08, cp_bl(text=text), "VR-047")
    assert "carrier not named" in " ".join(r.message for r in res).lower()


# ---------------------------------------------------------------- 2. 46A items
def test_combined_quality_and_weight_item_asks_for_both_documents():
    types = [r.doc_type for r in required_docs(ctx(LC08)) or []]
    assert DocType.INSPECTION_CERTIFICATE in types and DocType.WEIGHT_LIST in types


def test_multimodal_transport_document_and_warranty_certificate_are_recognised():
    items = required_docs(ctx(LC09)) or []
    assert all(r.doc_type is not None for r in items), [r.label for r in items if r.doc_type is None]
    types = [r.doc_type for r in items]
    assert DocType.BILL_OF_LADING in types and DocType.BENEFICIARY_CERTIFICATE in types


# ---------------------------------------------------------------- 3. quantity in the credit's unit
def invoice(*lines) -> VDoc:
    m = CommercialInvoice(total_amount=E("486,000.00", D("486000.00")), currency=E("USD", "USD"),
                          line_items=[LineItem(quantity=E(str(q), D(q)), unit=E(u), amount=E(str(a), D(a)))
                                      for q, u, a in lines])
    return VDoc(id="inv", filename="inv.pdf", doc_type=DocType.COMMERCIAL_INVOICE, model=m, text="COMMERCIAL INVOICE",
                sha256="i")


def test_spares_in_sets_are_not_counted_as_units_of_plant():
    inv = invoice((2, "UNITS", 428000), (2, "SETS", 58000), (1, "LOT", 18500))
    assert invoice_quantity(inv, "UNITS") == 2
    assert [r.outcome for r in outcomes(LC09, inv, "VR-068")] == [Outcome.PASS]


def test_too_many_units_still_fails():
    inv = invoice((3, "UNITS", 642000), (2, "SETS", 58000))
    assert Outcome.FAIL in [r.outcome for r in outcomes(LC09, inv, "VR-068")]


# ---------------------------------------------------------------- 4. insurance route from 44A to 44B
def insurance(frm, to) -> VDoc:
    m = InsuranceDocument(issuer_name=E("GULF STAR INSURANCE PSC"), voyage_from=E(frm), voyage_to=E(to))
    return VDoc(id="ins", filename="ins.pdf", doc_type=DocType.INSURANCE_DOCUMENT, model=m,
                text="MARINE INSURANCE CERTIFICATE\nGULF STAR INSURANCE PSC\n", sha256="n")


def test_insurance_from_place_of_receipt_to_place_of_delivery_passes():
    ins = insurance("SELLER'S WORKS, INDUSTRIAL AREA 15, SHARJAH, UAE", "ICD TUGHLAKABAD, NEW DELHI, INDIA")
    assert Outcome.FAIL not in [r.outcome for r in outcomes(LC09, ins, "VR-067")]


def test_port_to_port_insurance_fails_when_credit_names_inland_places():
    ins = insurance("KHOR FAKKAN PORT, SHARJAH, UAE", "MUNDRA PORT, GUJARAT, INDIA")
    res = outcomes(LC09, ins, "VR-067")
    assert Outcome.FAIL in [r.outcome for r in res] and "44A" in " ".join(r.message for r in res)
