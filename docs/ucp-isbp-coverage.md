# UCP 600 / ISBP 745 checklist: coverage in the rulebook

Source: the bank's workbook *Initial UCP and ISBP Validation Rules.xlsx*. It has two sheets: "UCP 600 – Top 10 LC document checks" and "ISBP 745 – Top 10 LC examination practices".

The table below shows, for each check, which rules apply it and what changed for rulebook version `2026.12-v2`. Rule details are in [rulebook.md](rulebook.md).

**Status key**

- **Already covered**: the rulebook already did this.
- **Extended**: an existing rule was widened.
- **Fixed**: an existing rule was *stricter than the rules allow* and has been corrected.
- **New**: a rule that did not exist before.

## UCP 600

| # | Check | Rules | Status | What the platform does |
|---|---|---|---|---|
| 1 | Expiry and place of presentation (Arts. 6, 29) | VR-049, VR-020, VR-044 | Extended | Presentation must be on or before expiry. If the last day falls on a weekend, it moves to the next banking day (Art. 29(a)); the examiner confirms the bank was closed that day. The latest shipment date is never extended (Art. 29(c), stated on VR-044). The examiner is asked to confirm presentation at the place of expiry. |
| 2 | Shipment date and presentation period (Arts. 14(c), 19-25, 29(c)) | VR-044, VR-049 | Extended | Shipment must be on or before the latest shipment date. The presentation period is 21 days after shipment, or the period the credit states, and never later than expiry. It now applies only when an **original** transport document is presented. Presentation date = the day the last document of the pack was received. In training mode it is the draft's date instead. |
| 3 | Required documents, originals and copies (Arts. 14(g)-(h), 17) | **VR-056**, **VR-057** | New | The credit's numbered *documents required* list is read and each item is matched to a document type. A missing document is a discrepancy. A document the credit doesn't ask for is reported as *disregarded* (info). A copy is rejected where the credit asks for an original. The required original/copy counts are listed for the examiner to confirm. Packs with no shipment documents yet (pre-issuance) are not asked for them. |
| 4 | No conflicting data (Art. 14(d)) | VR-060, VR-061, VR-062, VR-010, **VR-064** | Extended | Already compared: weights, packages, quantities, references, container, vessel and parties. New: ports and country of origin on every document must not conflict with the credit. Matching is tolerant of different wording. |
| 5 | Commercial invoice (Arts. 18, 38) | VR-040, VR-041, VR-042, VR-006 | Fixed + extended | VR-006 used to fail every unsigned invoice. An invoice now needs a signature only if the credit asks for a signed one (18(a)(iv)). Under a *transferable* credit, an invoice from another party goes to the examiner instead of failing (Art. 38). Issuer = beneficiary, buyer = applicant, currency and description were already checked. |
| 6 | Transport document (Arts. 19-25, 27) | VR-044 to VR-048, **VR-066** | Extended | B/L: the carrier must now be named (20(a)(i)). The word "clean" is not required: only clauses declaring defective goods or packaging fail. Air waybill (new, Art. 23): carrier named, signed for the carrier, airports as in the credit, "original for consignor/shipper". |
| 7 | Insurance document and coverage (Art. 28) | VR-050, VR-051, VR-052, **VR-067** | Extended + new | If the CIF/CIP value is unknown, the 110% minimum is taken on the greater of the amount drawn and the gross invoice value (28(f)(ii)). New checks: issued by an insurer or underwriter, cover notes refused (28(c)), all originals if more than one was issued (28(b)), and cover from the shipment port to the discharge port (28(f)(iii)). |
| 8 | Amount, quantity and unit-price tolerances (Art. 30) | VR-041, **VR-068** | Extended + new | "About" / "approximately" allows ±10% on the amount (VR-041) and on the quantity. Otherwise bulk goods get 5% (only if the amount is not exceeded), and quantities counted in pieces, cartons and similar units get **no** tolerance. There is no blanket 5%. |
| 9 | Partial and instalment shipments (Arts. 31-32) | **VR-069** | New | Partial shipments are allowed unless the credit prohibits them. If prohibited, the invoice must cover the full quantity, the amount may be at most 5% short (30(c)), and all B/Ls must show one vessel/journey. An instalment schedule in the credit becomes a manual check (Art. 32). |
| 10 | Examination and refusal deadlines (Arts. 14(b), 16) | **VR-059** | New | Shows the deadline: 5 banking days after the day the documents were received (weekends skipped; holidays are checked by the examiner). Reminds the examiner that a refusal must be **one** notice listing every discrepancy and the disposition of the documents, and that seeking a waiver does not extend the deadline. Once the deadline has passed it warns that the bank can no longer refuse (16(f)). |

## ISBP 745

| # | Check | Rules | Status | What the platform does |
|---|---|---|---|---|
| 1 | Equivalent abbreviations (A1) | VR-040, VR-062, VR-072, all party matching | Extended | Name matching now treats common abbreviations as the full word: Intl = International, Trdg = Trading, Bros = Brothers, Mfg = Manufacturing, & = and, Pvt/Ltd/Co = legal suffix. Ambiguous short forms (Ind, Exp, Inv) are deliberately not expanded. |
| 2 | Certificate signatures and dates (A3-A5) | VR-006, VR-007 | Fixed | Certificates, declarations and statements, transport and insurance documents, and drafts must be signed. Invoices, packing lists and weight lists need a signature only when the credit says "signed". Dates on certificates are required by VR-007. |
| 3 | Copies of transport documents (A6) | **VR-057**, VR-047, VR-049, VR-002 | Fixed + new | A copy B/L that the credit asks for is no longer flagged as a specimen (VR-002) and is not examined under the Art. 20 original-document rules (VR-047 → not applicable). No presentation period is applied to copies unless the credit sets one. Expiry still applies. |
| 4 | Dates on drafts, insurance and transport (A11(a)) | VR-007, VR-009, VR-044, VR-051 | Already covered | Draft issue date, insurance date and B/L on-board / AWB date are mandatory data. They are checked for plausibility and against the shipment date. |
| 5 | Evidence of pre-shipment events (A12) | **VR-071** (moved out of VR-054) | New | If the credit asks a certificate to evidence an event before shipment, a certificate dated after shipment is accepted only if its title or content shows the event happened before shipment. If the credit says "**dated** before shipment", the date itself must be on or before shipment. Applies to inspection certificates, beneficiary certificates, certificates of origin and weight lists. |
| 6 | Invoice type and title (C1) | **VR-065** | New | Pro forma, provisional and draft invoices are refused unless the credit accepts them. Any other invoice title, including plain "Invoice", is accepted. |
| 7 | Invoice issuer and name changes (C2) | VR-040 | Extended | An invoice in a new company name is accepted when it states the beneficiary's former name ("formerly ..."). Transferred credits: see UCP row 5. |
| 8 | Invoice description and actual shipment (C3-C5) | VR-042, VR-060, VR-068 | Already covered | The description must correspond with the credit (wording may differ; the examiner judges conflicts). Unit prices are checked against the proforma. Quantities must agree across the invoice, packing list, B/L and inspection certificate. |
| 9 | Certificate of origin: form and issuer (L1-L4) | VR-053 | Extended | Origin as the credit requires. A required **form** is checked: CEPA (relevant for UAE–India), GSP / Form A, AIFTA, SAFTA, APTA, preferential or non-preferential. A "Chamber of Commerce" requirement is met by any chamber, e.g. a Chamber of Commerce and Industry. If the credit names no issuer, anyone, including the beneficiary, may issue it. Another named issuer is routed to the examiner. The CO must quote the invoice it relates to. |
| 10 | Certificate of origin: parties and data (L5-L7) | **VR-072**, VR-064, VR-053, VR-062 | Fixed + new | VR-053 used to fail a CO whose exporter was not the beneficiary; this is allowed (L6). Consignee (L5): it must match the transport document's consignee. If the B/L is "to order" or to a bank, it may be the applicant or another party named in the credit, never the beneficiary. Origin on other documents must agree with the credit (L7, VR-064). |

## Other corrections made along the way

- **VR-062 (third-party documents):** UCP 600 14(k) says the shipper or consignor need not be the beneficiary. The rule used to fail this by default. It now fails only when the credit says third-party documents are not acceptable. A draft must still be drawn by the beneficiary.
- **Edition note (from the workbook):** older rules cite ISBP 821 (2023); the rules added from this workbook cite ISBP 745 (2013) paragraph numbers, as the workbook does. Confirm which edition the bank follows before production use. Paragraph numbers should be checked against the licensed ICC text.

## Limits

- **Banking days:** only weekends are skipped. Public holidays at the place of presentation are not known, so the examiner confirms them.
- **Presentation date:** the date the last document of the pack was uploaded (UTC).
- **Originals vs copies:** a document counts as a copy only when it says so on its face ("non-negotiable copy", "copy"). The number of originals presented cannot be seen from a scan, so it is a manual confirmation.
- **Matching documents to the credit's list:** done by keywords in each numbered item of field 46A. Items that can't be matched are listed for the examiner.
- **Existing packs:** they still carry their old verdicts. Click **Re-run checks** on the dashboard to apply the new rules.
