"""The 'LC Docs' sample pack (samples/lc_docs) as extracted documents, for deterministic rulebook tests.

Values are exactly as printed on the sample documents; text comes from the real PDFs.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pymupdf
from te_domain.common import Evidenced
from te_domain.documents import (
    AirWaybill,
    BillOfLading,
    BoardResolution,
    CertificateOfOrigin,
    CommercialInvoice,
    DocType,
    DraftBillOfExchange,
    ImportPermit,
    InspectionCertificate,
    InsuranceDocument,
    LcApplication,
    LineItem,
    PackingList,
    ProformaInvoice,
    TradeLicence,
)
from te_rules.verification import PackContext, VDoc

PACK = Path(__file__).resolve().parents[3] / "samples" / "lc_docs" / "Import_LC_Complete_Document_Pack.pdf"


def E(raw, value=None, page=1, conf=0.95):
    if value is None and raw is not None:
        value = raw
    return Evidenced(raw=None if raw is None else str(raw), value=value, page_no=page,
                     bbox=(0.1, 0.1, 0.3, 0.12), confidence=conf, grounding_score=1.0)


def D(s):
    return Decimal(s)


def dt(y, m, d):
    return date(y, m, d)


def _texts() -> dict[int, str]:
    with pymupdf.open(PACK) as doc:
        return {i + 1: p.get_text() for i, p in enumerate(doc)}


def _items():
    rows = [("Teak Wood Dining Table, 6-seater, natural finish (Model RH-DT-06)", "9403.60", "40", "350.00", "14,000.00"),
            ("Teak Wood Dining Chair, cushioned (Model RH-DC-04)", "9401.69", "160", "40.00", "6,400.00"),
            ("Teak Wood Console Cabinet, 2-door (Model RH-CC-02)", "9403.60", "50", "120.00", "6,000.00"),
            ("Teak Wood Wall Shelf Unit, 5-tier (Model RH-WS-05)", "9403.60", "80", "20.00", "1,600.00")]
    return [LineItem(description=E(a), hs_code=E(h), quantity=E(q, D(q)), unit=E("pcs"),
                     unit_price=E(p, D(p)), amount=E(m, D(m.replace(",", "")))) for a, h, q, p, m in rows]


APP, BEN = "Al Noor Home Decor LLC", "Riya Handicrafts Private Limited"
BANK = "Gulf Meridian Bank PJSC"
LC_NO = "ILC-2026-000101"


def build_pack() -> dict[str, VDoc]:
    t = _texts()
    common_inv = dict(seller_name=E(BEN), buyer_name=E(APP), currency=E("USD", "USD"),
                      total_amount=E("28,000.00", D("28000.00")),
                      amount_in_words=E("US Dollars Twenty-Eight Thousand Only"), incoterm=E("CIF"),
                      incoterm_place=E("Jebel Ali"), country_of_origin=E("India"),
                      port_of_loading=E("Chennai Port, India"), port_of_discharge=E("Jebel Ali Port, Dubai, UAE"),
                      total_quantity=E("330", D(330)), line_items=_items(), signed=E("Riya Sharma", True),
                      signatory_name=E("Riya Sharma"))
    docs = {
        "lc": (LcApplication(
            document_number=E("LCA-2026-000101"), issue_date=E("30-Nov-2026", dt(2026, 11, 30)),
            lc_number_reference=E(LC_NO), applicant_name=E(APP), beneficiary_name=E(BEN), issuing_bank=E(BANK),
            advising_bank=E("Marina Sample Bank Ltd"), currency=E("USD", "USD"), amount=E("28,000.00", D("28000.00")),
            tolerance=E("None (exact amount)"), available_by=E("BY SIGHT PAYMENT"),
            expiry_date=E("01-Mar-2027", dt(2027, 3, 1)), expiry_place=E("Chennai, India"),
            latest_shipment_date=E("15-Jan-2027", dt(2027, 1, 15)), presentation_period_days=E("21", 21),
            partial_shipments=E("NOT ALLOWED"), transhipment=E("ALLOWED"), port_of_loading=E("Chennai Port, India"),
            port_of_discharge=E("Jebel Ali Port, Dubai, UAE"), incoterm=E("CIF"), incoterm_place=E("Jebel Ali"),
            country_of_origin=E("India"), proforma_reference=E("RH/PI/2026/041"),
            insurance_coverage_pct=E("110", D(110)), goods_description=E("Teak wood furniture: dining tables, dining "
                                                                          "chairs, console cabinets and wall shelf units"),
            signatories=E("Ahmed Al Farsi, Manager; Fatima Al Farsi, Partner"), signed=E("Ahmed Al Farsi", True),
            signatory_name=E("Ahmed Al Farsi, Fatima Al Farsi")), t[2] + t[3]),
        "pi": (ProformaInvoice(document_number=E("RH/PI/2026/041"), issue_date=E("10-Nov-2026", dt(2026, 11, 10)),
                               valid_until=E("10-Dec-2026", dt(2026, 12, 10)), **common_inv), t[4]),
        "permit": (ImportPermit(
            document_number=E("SIP-2026-004511"), issue_date=E("01-Nov-2026", dt(2026, 11, 1)),
            valid_from=E("01-Nov-2026", dt(2026, 11, 1)), valid_until=E("30-Apr-2027", dt(2027, 4, 30)),
            importer_name=E(APP), supplier_name=E(BEN), country_of_origin=E("India"), currency=E("USD", "USD"),
            max_value=E("50,000.00", D("50000.00")), hs_codes=E("9403.60 / 9401.69"), port_of_entry=E("Jebel Ali Port"),
            trade_licence_reference=E("SAMPLE-TL-000123"), issuer_name=E("Emirate Sample Trade Authority"),
            signed=E("E. S. Authority", True)), t[5]),
        "licence": (TradeLicence(
            document_number=E("SAMPLE-TL-000123"), issue_date=E("01-Apr-2026", dt(2026, 4, 1)),
            expiry_date=E("31-Mar-2027", dt(2027, 3, 31)), trade_name=E(APP), legal_form=E("LLC"),
            business_activities=E("Trading in home decor, furniture and furnishing items (import, wholesale and retail)"),
            owners=E("Ahmed Al Farsi (Owner and Manager, 60 percent); Fatima Al Farsi (Partner, 40 percent)"),
            signed=E("D. E. D.", True)), t[6]),
        "resolution": (BoardResolution(
            issue_date=E("25-Nov-2026", dt(2026, 11, 25)), company_name=E(APP), bank_name=E(BANK), beneficiary_name=E(BEN),
            currency=E("USD", "USD"), max_amount=E("28,000.00", D("28000.00")),
            authorised_signatories=E("Mr. Ahmed Al Farsi and Mrs. Fatima Al Farsi"), signing_rule=E("acting jointly"),
            proforma_reference=E("RH/PI/2026/041"), trade_licence_reference=E("SAMPLE-TL-000123"),
            signed=E("Ahmed Al Farsi", True)), t[7]),
        "invoice": (CommercialInvoice(
            document_number=E("RH/INV/2026/118"), issue_date=E("18-Dec-2026", dt(2026, 12, 18)),
            lc_number_reference=E(LC_NO), proforma_reference=E("RH/PI/2026/041"),
            import_permit_reference=E("SIP-2026-004511"), bl_reference=E("SOL-MAA-261220-001"),
            vessel_name=E("MV SAMPLE VOYAGER / 0112E"), container_number=E("SMPU1234560"),
            number_of_packages=E("95", D(95)), net_weight=E("3,900", D(3900)), gross_weight=E("4,640", D(4640)),
            goods_description=E("Teak wood furniture"), **common_inv), t[8]),
        "packing": (PackingList(
            document_number=E("RH/PL/2026/118"), issue_date=E("18-Dec-2026", dt(2026, 12, 18)), lc_number_reference=E(LC_NO),
            exporter=E(BEN), consignee=E(APP), invoice_reference=E("RH/INV/2026/118"), bl_reference=E("SOL-MAA-261220-001"),
            vessel_name=E("MV SAMPLE VOYAGER / 0112E"), container_number=E("SMPU1234560"),
            total_quantity=E("330", D(330)), number_of_packages=E("95", D(95)), net_weight=E("3,900", D(3900)),
            gross_weight=E("4,640", D(4640)), measurement_cbm=E("25.20", D("25.20")), signed=E("Riya Sharma", True)), t[9]),
        "bl": (BillOfLading(
            document_number=E("SOL-MAA-261220-001"), issue_date=E("20-Dec-2026", dt(2026, 12, 20)),
            lc_number_reference=E(LC_NO), carrier_name=E("Sample Ocean Lines"),
            signatory_capacity=E("as agent for and on behalf of the carrier"), shipper=E(BEN),
            consignee=E("TO ORDER OF GULF MERIDIAN BANK PJSC"), notify_party=E(APP + ", Unit 4, Al Quoz"),
            vessel_name=E("MV SAMPLE VOYAGER"), voyage_number=E("0112E"), port_of_loading=E("Chennai Port, India"),
            port_of_discharge=E("Jebel Ali Port, Dubai, UAE"), on_board_date=E("20-Dec-2026", dt(2026, 12, 20)),
            on_board_notation=E("SHIPPED ON BOARD DATE 20-Dec-2026", True), freight=E("FREIGHT PREPAID (CIF)"),
            originals_issued=E("THREE (3)", 3), invoice_reference=E("RH/INV/2026/118"), number_of_packages=E("95", D(95)),
            gross_weight=E("4,640.000", D("4640.000")), measurement_cbm=E("25.200", D("25.200")),
            container_numbers=E("SMPU1234560"), signed=E("S. Ocean Lines", True)), t[10]),
        "insurance": (InsuranceDocument(
            document_number=E("SMA/MC/2026/7788"), issue_date=E("18-Dec-2026", dt(2026, 12, 18)),
            lc_number_reference=E(LC_NO), insured_party=E(BEN), currency=E("USD", "USD"),
            insured_amount=E("30,800.00", D("30800.00")),
            amount_in_words=E("US Dollars Thirty Thousand Eight Hundred Only"),
            risks_covered=E("Institute Cargo Clauses (A) 1/1/09; Institute War Clauses (Cargo); Institute Strikes Clauses"),
            claims_payable_at=E("Dubai, United Arab Emirates, in USD"), voyage_from=E("Chennai Port, India"),
            voyage_to=E("Jebel Ali Port, Dubai, UAE"), vessel_name=E("MV SAMPLE VOYAGER / 0112E"),
            invoice_reference=E("RH/INV/2026/118"), bl_reference=E("SOL-MAA-261220-001"),
            signed=E("S. M. Assurance", True)), t[12]),
        "co": (CertificateOfOrigin(
            document_number=E("MSCC/COO/2026/5521"), issue_date=E("18-Dec-2026", dt(2026, 12, 18)),
            issuer_name=E("Madras Sample Chamber of Commerce and Industry"), lc_number_reference=E(LC_NO), exporter=E(BEN),
            consignee=E(APP), country_of_origin=E("INDIA"), country_of_destination=E("United Arab Emirates"),
            vessel_name=E("MV SAMPLE VOYAGER"), invoice_reference=E("RH/INV/2026/118"), number_of_packages=E("95", D(95)),
            gross_weight=E("4,640", D(4640)), signed=E("M. S. Chamber", True)), t[13]),
        "inspection": (InspectionCertificate(
            document_number=E("SQI/INS/2026/3310"), issue_date=E("16-Dec-2026", dt(2026, 12, 16)),
            issuer_name=E("Sample Quality Inspectors (India) Pvt Ltd"), lc_number_reference=E(LC_NO),
            requested_by=E(BEN), buyer_name=E(APP), invoice_reference=E("RH/INV/2026/118"),
            total_quantity=E("330", D(330)), number_of_packages=E("95", D(95)), net_weight=E("3,900", D(3900)),
            gross_weight=E("4,640", D(4640)),
            conclusion=E("The goods inspected were found to conform to the contract and to the terms of the LC."),
            signed=E("K. Inspector", True)), t[14]),
        "draft": (DraftBillOfExchange(
            document_number=E("RH/BE/2026/118"), issue_date=E("24-Dec-2026", dt(2026, 12, 24)), lc_number_reference=E(LC_NO),
            currency=E("USD", "USD"), amount=E("28,000.00", D("28000.00")),
            amount_in_words=E("US Dollars Twenty-Eight Thousand Only"), tenor=E("At sight"),
            drawee=E("Gulf Meridian Bank PJSC, Trade Services Centre, Dubai"), drawer=E(BEN),
            payee=E("MARINA SAMPLE BANK LTD"), invoice_reference=E("RH/INV/2026/118"), bl_reference=E("SOL-MAA-261220-001"),
            signed=E("Riya Sharma", True)), t[15]),
    }
    return {k: VDoc(id=k, filename=f"{k}.pdf", doc_type=m.doc_type, model=m, text=txt) for k, (m, txt) in docs.items()}


def awb_doc() -> VDoc:
    t = _texts()
    m = AirWaybill(document_number=E("000-0000 0001"), issue_date=E("20-Dec-2026", dt(2026, 12, 20)),
                   lc_number_reference=E(LC_NO), shipper=E(BEN), consignee=E(BANK), notify_party=E(APP),
                   airport_of_departure=E("Chennai (MAA), India"), airport_of_destination=E("Dubai (DXB), UAE"),
                   flight_date=E("21-Dec-2026", dt(2026, 12, 21)), freight=E("FREIGHT PREPAID"),
                   number_of_packages=E("95", D(95)), gross_weight=E("4,640.0", D("4640.0")), signed=E("S. Air Cargo", True))
    return VDoc(id="awb", filename="awb.pdf", doc_type=DocType.AIR_WAYBILL, model=m, text=t[11])


def ctx_for(docs: dict[str, VDoc], **kw) -> PackContext:
    return PackContext(docs=list(docs.values()), today=kw.pop("today", date(2027, 1, 5)),
                       training_mode=kw.pop("training_mode", True), **kw)


MT700 = PACK.parent / "12_LC_MT700_ILC-2026-000101.txt"


def mt700_doc(text: str | None = None) -> VDoc:
    """The issued credit as a SWIFT MT700 text file, read by the deterministic parser."""
    from te_domain.swift_mt700 import lines_from_text, parse_mt700

    t = text if text is not None else MT700.read_text(encoding="utf-8")
    m = parse_mt700(lines_from_text(t))
    return VDoc(id="mt700", filename="mt700.txt", doc_type=DocType.DOCUMENTARY_CREDIT, model=m, text=t)
