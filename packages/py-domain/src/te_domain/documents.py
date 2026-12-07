"""Structured trade-document models. Every leaf is an ``Evidenced`` value so it can be shown with its source.

Covers the full import-LC deal: pre-issuance (LC application, proforma, import permit, trade licence, board
resolution) and shipment documents (invoice, packing list, B/L, AWB, insurance, origin, inspection, draft).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum

from pydantic import Field

from te_domain.common import Evidenced, Model


class DocType(StrEnum):
    DOCUMENTARY_CREDIT = "documentary_credit"  # the issued credit (SWIFT MT700): source of truth for the terms
    LC_APPLICATION = "lc_application"
    PROFORMA_INVOICE = "proforma_invoice"
    IMPORT_PERMIT = "import_permit"
    TRADE_LICENCE = "trade_licence"
    BOARD_RESOLUTION = "board_resolution"
    COMMERCIAL_INVOICE = "commercial_invoice"
    BILL_OF_LADING = "bill_of_lading"
    AIR_WAYBILL = "air_waybill"
    INSURANCE_DOCUMENT = "insurance_document"
    CERTIFICATE_OF_ORIGIN = "certificate_of_origin"
    PACKING_LIST = "packing_list"
    WEIGHT_LIST = "weight_list"
    INSPECTION_CERTIFICATE = "inspection_certificate"
    BENEFICIARY_CERTIFICATE = "beneficiary_certificate"
    DRAFT_BILL_OF_EXCHANGE = "draft_bill_of_exchange"
    OTHER = "other"


DOC_TYPE_LABELS: dict[DocType, str] = {
    DocType.DOCUMENTARY_CREDIT: "Documentary credit (MT700)",
    DocType.LC_APPLICATION: "LC application", DocType.PROFORMA_INVOICE: "Proforma invoice",
    DocType.IMPORT_PERMIT: "Import permit", DocType.TRADE_LICENCE: "Trade licence",
    DocType.BOARD_RESOLUTION: "Board resolution", DocType.COMMERCIAL_INVOICE: "Commercial invoice",
    DocType.BILL_OF_LADING: "Bill of lading", DocType.AIR_WAYBILL: "Air waybill",
    DocType.INSURANCE_DOCUMENT: "Insurance document", DocType.CERTIFICATE_OF_ORIGIN: "Certificate of origin",
    DocType.PACKING_LIST: "Packing list", DocType.WEIGHT_LIST: "Weight list",
    DocType.INSPECTION_CERTIFICATE: "Inspection certificate",
    DocType.BENEFICIARY_CERTIFICATE: "Beneficiary certificate",
    DocType.DRAFT_BILL_OF_EXCHANGE: "Bill of exchange (draft)", DocType.OTHER: "Other / unrecognised",
}

E = Evidenced  # brevity


def _s() -> E[str]:
    return E[str]()


class LineItem(Model):
    description: E[str] = Field(default_factory=E[str])
    hs_code: E[str] = Field(default_factory=E[str])
    quantity: E[Decimal] = Field(default_factory=E[Decimal])
    unit: E[str] = Field(default_factory=E[str])
    unit_price: E[Decimal] = Field(default_factory=E[Decimal])
    amount: E[Decimal] = Field(default_factory=E[Decimal])


class BaseDoc(Model):
    doc_type: DocType
    document_number: E[str] = Field(default_factory=E[str])
    issue_date: E[date] = Field(default_factory=E[date])
    issuer_name: E[str] = Field(default_factory=E[str])
    lc_number_reference: E[str] = Field(default_factory=E[str])
    signed: E[bool] = Field(default_factory=E[bool])
    signatory_name: E[str] = Field(default_factory=E[str])
    title: E[str] = Field(default_factory=E[str])  # document title as printed
    goods_description: E[str] = Field(default_factory=E[str])


# ---------------------------------------------------------------- pre-issuance / KYC documents
class LcApplication(BaseDoc):
    doc_type: DocType = DocType.LC_APPLICATION
    applicant_name: E[str] = Field(default_factory=E[str])
    beneficiary_name: E[str] = Field(default_factory=E[str])
    issuing_bank: E[str] = Field(default_factory=E[str])
    advising_bank: E[str] = Field(default_factory=E[str])
    currency: E[str] = Field(default_factory=E[str])
    amount: E[Decimal] = Field(default_factory=E[Decimal])
    tolerance: E[str] = Field(default_factory=E[str])
    available_by: E[str] = Field(default_factory=E[str])
    expiry_date: E[date] = Field(default_factory=E[date])
    expiry_place: E[str] = Field(default_factory=E[str])
    latest_shipment_date: E[date] = Field(default_factory=E[date])
    presentation_period_days: E[int] = Field(default_factory=E[int])
    partial_shipments: E[str] = Field(default_factory=E[str])
    transhipment: E[str] = Field(default_factory=E[str])
    port_of_loading: E[str] = Field(default_factory=E[str])
    port_of_discharge: E[str] = Field(default_factory=E[str])
    incoterm: E[str] = Field(default_factory=E[str])
    incoterm_place: E[str] = Field(default_factory=E[str])
    country_of_origin: E[str] = Field(default_factory=E[str])
    proforma_reference: E[str] = Field(default_factory=E[str])
    insurance_coverage_pct: E[Decimal] = Field(default_factory=E[Decimal])
    documents_required: E[str] = Field(default_factory=E[str])
    additional_conditions: E[str] = Field(default_factory=E[str])
    signatories: E[str] = Field(default_factory=E[str])


class DocumentaryCredit(LcApplication):
    """The issued documentary credit, read field by field from a SWIFT MT700 (see te_domain.swift.mt700).

    Inherits the LC application fields so every rule that reads the credit terms works on either; the MT700 is
    preferred as the reference when both are in a pack.
    """

    doc_type: DocType = DocType.DOCUMENTARY_CREDIT
    sender_bic: E[str] = Field(default_factory=E[str])  # header block 1/2: the issuing bank
    receiver_bic: E[str] = Field(default_factory=E[str])  # header block 2: the advising bank
    sequence_of_total: E[str] = Field(default_factory=E[str])  # 27
    form_of_credit: E[str] = Field(default_factory=E[str])  # 40A
    pre_advice_reference: E[str] = Field(default_factory=E[str])  # 23
    applicable_rules: E[str] = Field(default_factory=E[str])  # 40E
    applicant_bank: E[str] = Field(default_factory=E[str])  # 51a
    applicant_address: E[str] = Field(default_factory=E[str])  # 50 (after the name)
    beneficiary_address: E[str] = Field(default_factory=E[str])  # 59 (after the name)
    beneficiary_account: E[str] = Field(default_factory=E[str])  # 59 (/account line)
    additional_amounts: E[str] = Field(default_factory=E[str])  # 39C
    available_with: E[str] = Field(default_factory=E[str])  # 41a
    drafts_at: E[str] = Field(default_factory=E[str])  # 42C
    drawee: E[str] = Field(default_factory=E[str])  # 42a
    mixed_payment_details: E[str] = Field(default_factory=E[str])  # 42M
    deferred_payment_details: E[str] = Field(default_factory=E[str])  # 42P
    place_of_receipt: E[str] = Field(default_factory=E[str])  # 44A
    place_of_delivery: E[str] = Field(default_factory=E[str])  # 44B
    shipment_period: E[str] = Field(default_factory=E[str])  # 44D
    presentation_period: E[str] = Field(default_factory=E[str])  # 48 (as printed)
    confirmation_instructions: E[str] = Field(default_factory=E[str])  # 49
    requested_confirmation_party: E[str] = Field(default_factory=E[str])  # 58a
    reimbursing_bank: E[str] = Field(default_factory=E[str])  # 53a
    charges: E[str] = Field(default_factory=E[str])  # 71D
    special_payment_conditions_beneficiary: E[str] = Field(default_factory=E[str])  # 49G
    special_payment_conditions_bank: E[str] = Field(default_factory=E[str])  # 49H
    instructions_to_bank: E[str] = Field(default_factory=E[str])  # 78
    advise_through_bank: E[str] = Field(default_factory=E[str])  # 57a
    sender_to_receiver_info: E[str] = Field(default_factory=E[str])  # 72Z
    swift_tags: list[str] = Field(default_factory=list)  # tags found, in order (for the completeness rule)
    swift_warnings: list[str] = Field(default_factory=list)  # format problems found while parsing


class ImportPermit(BaseDoc):
    doc_type: DocType = DocType.IMPORT_PERMIT
    importer_name: E[str] = Field(default_factory=E[str])
    supplier_name: E[str] = Field(default_factory=E[str])
    country_of_origin: E[str] = Field(default_factory=E[str])
    valid_from: E[date] = Field(default_factory=E[date])
    valid_until: E[date] = Field(default_factory=E[date])
    currency: E[str] = Field(default_factory=E[str])
    max_value: E[Decimal] = Field(default_factory=E[Decimal])
    hs_codes: E[str] = Field(default_factory=E[str])
    port_of_entry: E[str] = Field(default_factory=E[str])
    trade_licence_reference: E[str] = Field(default_factory=E[str])


class TradeLicence(BaseDoc):
    doc_type: DocType = DocType.TRADE_LICENCE
    trade_name: E[str] = Field(default_factory=E[str])
    legal_form: E[str] = Field(default_factory=E[str])
    expiry_date: E[date] = Field(default_factory=E[date])
    business_activities: E[str] = Field(default_factory=E[str])
    owners: E[str] = Field(default_factory=E[str])


class BoardResolution(BaseDoc):
    doc_type: DocType = DocType.BOARD_RESOLUTION
    company_name: E[str] = Field(default_factory=E[str])
    bank_name: E[str] = Field(default_factory=E[str])
    beneficiary_name: E[str] = Field(default_factory=E[str])
    currency: E[str] = Field(default_factory=E[str])
    max_amount: E[Decimal] = Field(default_factory=E[Decimal])
    authorised_signatories: E[str] = Field(default_factory=E[str])
    signing_rule: E[str] = Field(default_factory=E[str])  # jointly / severally / singly
    proforma_reference: E[str] = Field(default_factory=E[str])
    trade_licence_reference: E[str] = Field(default_factory=E[str])


# ---------------------------------------------------------------- commercial documents
class CommercialInvoice(BaseDoc):
    doc_type: DocType = DocType.COMMERCIAL_INVOICE
    seller_name: E[str] = Field(default_factory=E[str])
    seller_address: E[str] = Field(default_factory=E[str])
    buyer_name: E[str] = Field(default_factory=E[str])
    buyer_address: E[str] = Field(default_factory=E[str])
    currency: E[str] = Field(default_factory=E[str])
    total_amount: E[Decimal] = Field(default_factory=E[Decimal])
    amount_in_words: E[str] = Field(default_factory=E[str])
    incoterm: E[str] = Field(default_factory=E[str])
    incoterm_place: E[str] = Field(default_factory=E[str])
    country_of_origin: E[str] = Field(default_factory=E[str])
    port_of_loading: E[str] = Field(default_factory=E[str])
    port_of_discharge: E[str] = Field(default_factory=E[str])
    total_quantity: E[Decimal] = Field(default_factory=E[Decimal])
    quantity_unit: E[str] = Field(default_factory=E[str])
    proforma_reference: E[str] = Field(default_factory=E[str])
    import_permit_reference: E[str] = Field(default_factory=E[str])
    bl_reference: E[str] = Field(default_factory=E[str])
    vessel_name: E[str] = Field(default_factory=E[str])
    container_number: E[str] = Field(default_factory=E[str])
    number_of_packages: E[Decimal] = Field(default_factory=E[Decimal])
    net_weight: E[Decimal] = Field(default_factory=E[Decimal])
    gross_weight: E[Decimal] = Field(default_factory=E[Decimal])
    line_items: list[LineItem] = Field(default_factory=list)


class ProformaInvoice(CommercialInvoice):
    doc_type: DocType = DocType.PROFORMA_INVOICE
    valid_until: E[date] = Field(default_factory=E[date])


class PackingList(BaseDoc):
    doc_type: DocType = DocType.PACKING_LIST
    exporter: E[str] = Field(default_factory=E[str])
    consignee: E[str] = Field(default_factory=E[str])
    invoice_reference: E[str] = Field(default_factory=E[str])
    bl_reference: E[str] = Field(default_factory=E[str])
    vessel_name: E[str] = Field(default_factory=E[str])
    container_number: E[str] = Field(default_factory=E[str])
    port_of_loading: E[str] = Field(default_factory=E[str])
    port_of_discharge: E[str] = Field(default_factory=E[str])
    total_quantity: E[Decimal] = Field(default_factory=E[Decimal])
    number_of_packages: E[Decimal] = Field(default_factory=E[Decimal])
    gross_weight: E[Decimal] = Field(default_factory=E[Decimal])
    net_weight: E[Decimal] = Field(default_factory=E[Decimal])
    weight_unit: E[str] = Field(default_factory=E[str])
    measurement_cbm: E[Decimal] = Field(default_factory=E[Decimal])


# ---------------------------------------------------------------- transport documents
class BillOfLading(BaseDoc):
    doc_type: DocType = DocType.BILL_OF_LADING
    carrier_name: E[str] = Field(default_factory=E[str])
    signatory_capacity: E[str] = Field(default_factory=E[str])  # carrier | master | agent_for_carrier ...
    shipper: E[str] = Field(default_factory=E[str])
    consignee: E[str] = Field(default_factory=E[str])
    notify_party: E[str] = Field(default_factory=E[str])
    vessel_name: E[str] = Field(default_factory=E[str])
    voyage_number: E[str] = Field(default_factory=E[str])
    port_of_loading: E[str] = Field(default_factory=E[str])
    port_of_discharge: E[str] = Field(default_factory=E[str])
    place_of_receipt: E[str] = Field(default_factory=E[str])
    place_of_delivery: E[str] = Field(default_factory=E[str])
    place_of_issue: E[str] = Field(default_factory=E[str])
    on_board_date: E[date] = Field(default_factory=E[date])
    on_board_notation: E[bool] = Field(default_factory=E[bool])
    clauses: E[str] = Field(default_factory=E[str])  # superimposed clauses (unclean?)
    freight: E[str] = Field(default_factory=E[str])  # PREPAID | COLLECT | as printed
    originals_issued: E[int] = Field(default_factory=E[int])
    transhipment_indicated: E[bool] = Field(default_factory=E[bool])
    invoice_reference: E[str] = Field(default_factory=E[str])
    number_of_packages: E[Decimal] = Field(default_factory=E[Decimal])
    gross_weight: E[Decimal] = Field(default_factory=E[Decimal])
    weight_unit: E[str] = Field(default_factory=E[str])
    measurement_cbm: E[Decimal] = Field(default_factory=E[Decimal])
    container_numbers: E[str] = Field(default_factory=E[str])


class AirWaybill(BaseDoc):
    doc_type: DocType = DocType.AIR_WAYBILL
    carrier_name: E[str] = Field(default_factory=E[str])
    shipper: E[str] = Field(default_factory=E[str])
    consignee: E[str] = Field(default_factory=E[str])
    notify_party: E[str] = Field(default_factory=E[str])
    airport_of_departure: E[str] = Field(default_factory=E[str])
    airport_of_destination: E[str] = Field(default_factory=E[str])
    flight_number: E[str] = Field(default_factory=E[str])
    flight_date: E[date] = Field(default_factory=E[date])
    freight: E[str] = Field(default_factory=E[str])
    invoice_reference: E[str] = Field(default_factory=E[str])
    number_of_packages: E[Decimal] = Field(default_factory=E[Decimal])
    gross_weight: E[Decimal] = Field(default_factory=E[Decimal])


# ---------------------------------------------------------------- other shipment documents
class InsuranceDocument(BaseDoc):
    doc_type: DocType = DocType.INSURANCE_DOCUMENT
    insured_party: E[str] = Field(default_factory=E[str])
    currency: E[str] = Field(default_factory=E[str])
    insured_amount: E[Decimal] = Field(default_factory=E[Decimal])
    amount_in_words: E[str] = Field(default_factory=E[str])
    risks_covered: E[str] = Field(default_factory=E[str])
    claims_payable_at: E[str] = Field(default_factory=E[str])
    cover_effective_date: E[date] = Field(default_factory=E[date])
    voyage_from: E[str] = Field(default_factory=E[str])
    voyage_to: E[str] = Field(default_factory=E[str])
    vessel_name: E[str] = Field(default_factory=E[str])
    invoice_reference: E[str] = Field(default_factory=E[str])
    bl_reference: E[str] = Field(default_factory=E[str])
    originals_issued: E[int] = Field(default_factory=E[int])


class CertificateOfOrigin(BaseDoc):
    doc_type: DocType = DocType.CERTIFICATE_OF_ORIGIN
    exporter: E[str] = Field(default_factory=E[str])
    consignee: E[str] = Field(default_factory=E[str])
    country_of_origin: E[str] = Field(default_factory=E[str])
    country_of_destination: E[str] = Field(default_factory=E[str])
    vessel_name: E[str] = Field(default_factory=E[str])
    invoice_reference: E[str] = Field(default_factory=E[str])
    number_of_packages: E[Decimal] = Field(default_factory=E[Decimal])
    gross_weight: E[Decimal] = Field(default_factory=E[Decimal])


class InspectionCertificate(BaseDoc):
    doc_type: DocType = DocType.INSPECTION_CERTIFICATE
    requested_by: E[str] = Field(default_factory=E[str])
    buyer_name: E[str] = Field(default_factory=E[str])
    place_of_inspection: E[str] = Field(default_factory=E[str])
    invoice_reference: E[str] = Field(default_factory=E[str])
    total_quantity: E[Decimal] = Field(default_factory=E[Decimal])
    number_of_packages: E[Decimal] = Field(default_factory=E[Decimal])
    net_weight: E[Decimal] = Field(default_factory=E[Decimal])
    gross_weight: E[Decimal] = Field(default_factory=E[Decimal])
    conclusion: E[str] = Field(default_factory=E[str])


class DraftBillOfExchange(BaseDoc):
    doc_type: DocType = DocType.DRAFT_BILL_OF_EXCHANGE
    currency: E[str] = Field(default_factory=E[str])
    amount: E[Decimal] = Field(default_factory=E[Decimal])
    amount_in_words: E[str] = Field(default_factory=E[str])
    tenor: E[str] = Field(default_factory=E[str])
    drawee: E[str] = Field(default_factory=E[str])
    drawer: E[str] = Field(default_factory=E[str])
    payee: E[str] = Field(default_factory=E[str])
    place_of_drawing: E[str] = Field(default_factory=E[str])
    invoice_reference: E[str] = Field(default_factory=E[str])
    bl_reference: E[str] = Field(default_factory=E[str])


class GenericDocument(BaseDoc):
    doc_type: DocType = DocType.OTHER


MODEL_BY_TYPE: dict[DocType, type[BaseDoc]] = {
    DocType.DOCUMENTARY_CREDIT: DocumentaryCredit,
    DocType.LC_APPLICATION: LcApplication,
    DocType.PROFORMA_INVOICE: ProformaInvoice,
    DocType.IMPORT_PERMIT: ImportPermit,
    DocType.TRADE_LICENCE: TradeLicence,
    DocType.BOARD_RESOLUTION: BoardResolution,
    DocType.COMMERCIAL_INVOICE: CommercialInvoice,
    DocType.BILL_OF_LADING: BillOfLading,
    DocType.AIR_WAYBILL: AirWaybill,
    DocType.INSURANCE_DOCUMENT: InsuranceDocument,
    DocType.CERTIFICATE_OF_ORIGIN: CertificateOfOrigin,
    DocType.PACKING_LIST: PackingList,
    DocType.WEIGHT_LIST: PackingList,
    DocType.INSPECTION_CERTIFICATE: InspectionCertificate,
    DocType.DRAFT_BILL_OF_EXCHANGE: DraftBillOfExchange,
}


def model_for(doc_type: DocType | str) -> type[BaseDoc]:
    return MODEL_BY_TYPE.get(DocType(doc_type), GenericDocument)


# What each top-level field is, typed for normalisation (used by extraction post-processing).
def field_kinds(model: type[BaseDoc]) -> dict[str, str]:
    kinds: dict[str, str] = {}
    for name, f in model.model_fields.items():
        ann = str(f.annotation)
        if "Evidenced" not in ann:
            continue
        kinds[name] = ("decimal" if "Decimal" in ann else "date" if "date]" in ann else
                       "bool" if "bool" in ann else "int" if "int]" in ann else "str")
    return kinds
