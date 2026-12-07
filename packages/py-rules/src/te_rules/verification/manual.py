"""Checks a person must do for each document type, and where to verify with the responsible institution.

These cannot be decided from the document image alone. External sources are the *kind* of registry or API to use;
availability, licensing and access must be confirmed per bank and jurisdiction before integrating.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from te_domain.documents import DocType


@dataclass(frozen=True)
class ManualCheck:
    id: str
    title: str
    why: str
    how: str
    external_source: str | None = None

    def as_dict(self) -> dict[str, str | None]:
        return asdict(self)


COMMON = [
    ManualCheck("MC-ORIG", "Original, not a copy", "Only originals are operative where the credit calls for them.",
                "Inspect the paper / digital original; check original stamps, watermark, security paper or the "
                "digital signature certificate."),
    ManualCheck("MC-SIGN", "Signature / stamp genuine", "A signature can be copied onto a forged document.",
                "Compare with the specimen signature on file, or confirm with the issuer by a channel you obtained "
                "independently (not contact details printed on the document)."),
]

BY_TYPE: dict[DocType, list[ManualCheck]] = {
    DocType.LC_APPLICATION: [
        ManualCheck("MC-LC-1", "Applicant signatures vs signature card", "Prevents unauthorised applications.",
                    "Verify both signatures against the bank's signature verification system.",
                    "Core banking signature verification (internal)"),
        ManualCheck("MC-LC-2", "Credit limit and margin", "Credit risk.", "Confirm the sanctioned limit and margin "
                    "before issue.", "Core banking / limits system (internal)"),
    ],
    DocType.PROFORMA_INVOICE: [
        ManualCheck("MC-PI-1", "Seller is a genuine exporter", "Fictitious sellers are a classic LC fraud.",
                    "Check the exporter's registration (IEC / GSTIN for India) and legal-entity data.",
                    "India: DGFT IEC lookup, GST public taxpayer search; global: GLEIF LEI API"),
        ManualCheck("MC-PI-2", "Prices are market-plausible", "Over/under-invoicing is a TBML red flag.",
                    "Compare unit prices with market / historical prices for the HS code.",
                    "Trade statistics (UN Comtrade) or internal price database"),
    ],
    DocType.IMPORT_PERMIT: [
        ManualCheck("MC-IP-1", "Permit exists and is in force", "Forged permits are easy to produce.",
                    "Look up the permit number with the issuing trade / customs authority.",
                    "UAE: Dubai Trade / customs portal; issuing ministry e-services"),
    ],
    DocType.TRADE_LICENCE: [
        ManualCheck("MC-TL-1", "Licence registered and active", "Confirms the applicant legally exists.",
                    "Look up the licence number on the licensing authority's public register.",
                    "Dubai: Department of Economy & Tourism business licence enquiry; other emirates' DED portals"),
        ManualCheck("MC-TL-2", "Owners match KYC records", "Beneficial ownership / KYC.",
                    "Compare owners and managers with the customer KYC / UBO file.", "Bank KYC system (internal)"),
    ],
    DocType.BOARD_RESOLUTION: [
        ManualCheck("MC-BR-1", "Resolution properly passed", "Authority of signatories.",
                    "Check against the memorandum/articles: quorum, who may pass it, certification.",
                    "Company constitutional documents on file"),
    ],
    DocType.COMMERCIAL_INVOICE: [
        ManualCheck("MC-CI-1", "Goods description corresponds", "Needs human judgement (UCP 600 18(c)).",
                    "Read the description against the credit; wording may differ but must not conflict."),
    ],
    DocType.BILL_OF_LADING: [
        ManualCheck("MC-BL-1", "B/L and container exist with the carrier", "Fake B/Ls are the most common "
                    "trade-document fraud.", "Track the B/L / booking and container number with the carrier.",
                    "Carrier track & trace (DCSA Track & Trace API standard), or the eBL platform if electronic"),
        ManualCheck("MC-BL-2", "Vessel really sailed that route", "Detects phantom shipments and sanctions "
                    "evasion.", "Check the vessel's IMO number, flag and AIS position history around the "
                    "on-board date and ports.", "IMO GISIS; AIS data providers (e.g. MarineTraffic, Spire, Lloyd's "
                    "List Intelligence)"),
    ],
    DocType.AIR_WAYBILL: [
        ManualCheck("MC-AWB-1", "AWB exists with the airline", "Fake AWBs.",
                    "Track the AWB number (3-digit airline prefix + serial) with the airline.",
                    "Airline cargo tracking / IATA ONE Record-enabled systems"),
    ],
    DocType.INSURANCE_DOCUMENT: [
        ManualCheck("MC-INS-1", "Certificate issued by a licensed insurer", "Fake cover leaves the bank unsecured.",
                    "Confirm the certificate number with the insurer and that the insurer is licensed.",
                    "Insurer verification desk/portal; India: IRDAI list of insurers"),
    ],
    DocType.CERTIFICATE_OF_ORIGIN: [
        ManualCheck("MC-CO-1", "Certificate registered by the chamber", "Forged COs enable duty / sanctions "
                    "evasion.", "Verify the certificate number (or QR code) on the chamber's e-CO portal.",
                    "Issuing chamber e-CO verification; India: DGFT e-CoO platform for preferential COs"),
    ],
    DocType.INSPECTION_CERTIFICATE: [
        ManualCheck("MC-IC-1", "Certificate issued by the agency", "Inspection certificates are often forged.",
                    "Verify the certificate number with the inspection company.",
                    "Inspection company verification portal (e.g. SGS, Bureau Veritas, Intertek)"),
    ],
    DocType.DRAFT_BILL_OF_EXCHANGE: [
        ManualCheck("MC-BE-1", "Drawer's signature and endorsement", "Negotiability of the draft.",
                    "Check the drawer signs as on the invoice and any endorsement chain is complete."),
    ],
    DocType.PACKING_LIST: [
        ManualCheck("MC-PL-1", "Marks and numbers", "Links the paperwork to the physical cargo.",
                    "Compare shipping marks / crate numbers with the B/L and inspection report."),
    ],
}


def manual_checks_for(doc_type: DocType) -> list[ManualCheck]:
    if doc_type == DocType.OTHER:
        return [ManualCheck("MC-OTHER", "Identify the document", "Unrecognised documents are not checked.",
                            "Confirm what this document is and whether the credit requires it.")]
    if doc_type == DocType.DOCUMENTARY_CREDIT:  # a SWIFT message: no paper original, no wet signature
        return [
            ManualCheck("MC-LC-1", "MT700 matches the bank's record",
                        "Every document is checked against this message, so it must be the operative credit.",
                        "Compare with the credit in the trade-finance system (issued / received over SWIFT, same "
                        "reference and session).", "Trade finance system / SWIFT Alliance (internal)"),
            ManualCheck("MC-LC-2", "Amendments applied",
                        "An accepted MT707 amendment changes the terms the documents must meet.",
                        "Check for MT707 amendments accepted by the beneficiary and apply them before examining.",
                        "Trade finance system (internal)"),
        ]
    return [*COMMON, *BY_TYPE.get(doc_type, [])]
