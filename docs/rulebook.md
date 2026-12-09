# Document verification rulebook

Version `2026.12-v3` - 72 rules. Generated from the code by `scripts/export_rulebook.py`; do not edit by hand.

Every rule runs on each uploaded document and reports **pass**, **fail**, **warning**, **check manually** or **not applicable**, with the evidence (document, field, page, highlighted box). Cross-document rules compare a document with the other documents in the same *pack*. The credit terms come from the issued credit (**SWIFT MT700** `.txt`, see [mt700-mapping.md](mt700-mapping.md)); the **LC application** is the reference only when no MT700 is in the pack.

**Verdict:** a document is **Suspicious** if any *critical* or *major* rule fails or warns; otherwise it is **Verified**. *Check manually* items never change the verdict but must be completed by the reviewer. Training mode (`VERIFICATION_TRAINING_MODE=true`) downgrades SPECIMEN/SAMPLE marks and future dates to info, for sample packs only.

ISBP 821 paragraph references are indicative and must be confirmed against the licensed ICC text.

## Authenticity & integrity

| ID | Rule | Severity | Applies to | What it checks | Reference |
|---|---|---|---|---|---|
| VR-001 | Document type recognised | major | All documents | The document must be recognised as a known trade/KYC document type with good confidence, otherwise no type-specific checks can be applied. | - |
| VR-002 | No specimen / void / draft marking | major | All documents | Text such as SPECIMEN, SAMPLE, VOID, NOT A VALID DOCUMENT or DRAFT B/L means the document is not an operative original. | ISBP821 A27 |
| VR-003 | File not modified after creation | major | All documents | A PDF saved again after creation (incremental update) or with a modification date later than its creation date may have been edited. Digitally signed PDFs also add updates - check manually. | - |
| VR-004 | Readable source (text layer or good OCR) | minor | All documents | Digitally generated PDFs are read exactly; scanned pages rely on OCR. Low OCR confidence means values must be compared with the image. | - |
| VR-005 | Not a re-used / duplicate file | major | All documents | The identical file already uploaded in another pack can indicate a duplicate presentation or document re-use (a common trade-fraud pattern). The same document presented twice in one pack (e.g. a PDF and a scan of one B/L) is reported too: a second copy can be taken as an extra original or a second drawing, and it makes cross-document checks compare a document with itself. | - |
| VR-006 | Signed / authenticated | major | Documentary credit (MT700), LC application, Proforma invoice, Import permit, Trade licence, Board resolution, Commercial invoice, Packing list, Bill of lading, Air waybill, Insurance document, Certificate of origin, Inspection certificate, Bill of exchange (draft), Weight list, Beneficiary certificate | Transport and insurance documents, drafts and every certificate, declaration or statement must be signed. A commercial invoice, packing list or weight list needs a signature only when the credit asks for a signed one. The authenticity of the signature always needs a manual comparison. | UCP600 3, UCP600 18(a)(iv), ISBP745 A3-A5, ISBP821 A35 |
| VR-007 | Mandatory data present | major | Documentary credit (MT700), LC application, Proforma invoice, Import permit, Trade licence, Board resolution, Commercial invoice, Packing list, Bill of lading, Air waybill, Insurance document, Certificate of origin, Inspection certificate, Bill of exchange (draft) | Each document type must show its essential data (number, date, parties, amounts ...). | - |
| VR-008 | Extraction reliability | minor | All documents | Values the AI could not ground on the page, or read with low confidence, must be checked by a person against the document image. | - |
| VR-009 | Dates are plausible | major | All documents | A document dated in the future, or implausibly old, is a red flag. | - |
| VR-010 | Credit number quoted correctly | critical | Commercial invoice, Packing list, Bill of lading, Air waybill, Insurance document, Certificate of origin, Inspection certificate, Bill of exchange (draft), Weight list, Beneficiary certificate | Shipment documents must quote the documentary credit number of this deal, and it must match. | UCP600 14(d) |

## Internal consistency

| ID | Rule | Severity | Applies to | What it checks | Reference |
|---|---|---|---|---|---|
| VR-011 | Line amounts = quantity x unit price | major | Commercial invoice, Proforma invoice | Every invoice line must compute: quantity multiplied by unit price equals the line amount. | - |
| VR-012 | Line items add up to the total | major | Commercial invoice, Proforma invoice | The sum of the line amounts must equal the invoice total. | - |
| VR-014 | Amount in words = amount in figures | major | Commercial invoice, Proforma invoice, Insurance document, Bill of exchange (draft) | Where an amount is written in words and in figures, both must state the same amount. | ISBP821 B14 |
| VR-015 | Net weight not more than gross weight | major | Commercial invoice, Packing list, Inspection certificate, Weight list | Net weight can never exceed gross weight. | - |
| VR-016 | Validity dates are coherent | major | Proforma invoice, Import permit, Trade licence | Valid-from / issue date must be before valid-until / expiry date. | - |

## LC terms

| ID | Rule | Severity | Applies to | What it checks | Reference |
|---|---|---|---|---|---|
| VR-018 | MT700 complete and well-formed | major | Documentary credit (MT700) | The issued credit is the source of truth, so the message must be complete: every mandatory field present (27, 40A, 20, 31C, 40E, 31D, 50, 59, 32B, 41a, 49), in the SWIFT format, and following the network rules (44C or 44D, not both; drafts 42C and drawee 42a together, or 42M alone, or 42P alone). Rules other than UCP (e.g. ISP98) are flagged, because this rulebook applies UCP 600. | SWIFT MT700 network rules, UCP600 1 |
| VR-020 | LC dates are coherent | major | Documentary credit (MT700), LC application | Latest shipment date must fall after the application date and on or before the expiry date, leaving time to present documents. | UCP600 6(d), UCP600 14(c) |
| VR-021 | Credit issued as applied for | major | LC application | When the issued credit (MT700) is in the pack it is the reference for every check. The application must agree with it: amount, currency, parties, dates, ports, trade term, partial shipments, transhipment, presentation period and insurance cover. A difference means the credit was issued or amended on other terms - confirm it was agreed with the applicant. | - |
| VR-022 | Insurance cover requirement adequate | major | Documentary credit (MT700), LC application | Under CIF/CIP terms the credit should call for insurance of at least 110% of the value. | UCP600 28(f)(ii) |
| VR-023 | Proforma amount = LC amount | critical | Proforma invoice | The credit amount applied for must match the proforma invoice it is based on. | - |
| VR-024 | Proforma parties and terms = LC | major | Proforma invoice | Buyer/seller, trade term and ports on the proforma must match the LC application. | - |
| VR-025 | Proforma referenced and valid when LC applied | minor | Proforma invoice | The LC application should reference this proforma, and the proforma should still be valid on the application date. | - |

## Applicant KYC & authority

| ID | Rule | Severity | Applies to | What it checks | Reference |
|---|---|---|---|---|---|
| VR-026 | Licence holder = LC applicant | critical | Trade licence | The trade licence must belong to the LC applicant. | - |
| VR-027 | Trade licence valid for the life of the credit | major | Trade licence | The licence must be valid on the LC application date and should not expire before the credit. | - |
| VR-028 | Licensed activity covers the goods | minor | Trade licence | The applicant's licensed business activities should cover the goods being imported. | - |
| VR-029 | Import permit parties, origin and port match | major | Import permit | Importer = applicant, supplier = beneficiary, origin and port of entry as in the LC. | - |
| VR-030 | Import permit value covers the credit | major | Import permit | The permit's maximum value must cover the LC amount. | - |
| VR-031 | Import permit valid for the shipment | major | Import permit | The permit must be valid when the LC is applied for and still valid at the latest shipment date (goods arrive after shipment). | - |
| VR-032 | Import permit covers the HS codes | major | Import permit | Every HS code on the invoice/proforma must be covered by the import permit. | - |
| VR-033 | Board resolution authorises this credit | critical | Board resolution | The resolution must pre-date the application, name the issuing bank and beneficiary, and authorise at least the LC amount. | - |
| VR-034 | Signatories are authorised | critical | LC application, Board resolution | Whoever signed the LC application must be authorised by the board resolution (and sign jointly if required); authorised persons should be owners/managers on the trade licence. | - |
| VR-035 | Trade licence number consistent | major | Import permit, Board resolution | Documents quoting the applicant's trade licence must quote the same number as the licence. | - |

## Shipment documents vs credit

| ID | Rule | Severity | Applies to | What it checks | Reference |
|---|---|---|---|---|---|
| VR-040 | Invoice issued by beneficiary to applicant | major | Commercial invoice | The commercial invoice must appear issued by the beneficiary (or, under a transferred credit, the second beneficiary) and made out in the name of the applicant. Abbreviations are equivalent to the full words; an invoice in a beneficiary's new name is accepted if it states the former name. | UCP600 18(a)(i), UCP600 18(a)(ii), UCP600 38(g), ISBP745 A1, ISBP745 C2 |
| VR-041 | Invoice amount within the credit | critical | Commercial invoice | Invoice in the currency of the credit and not above the credit amount (plus any tolerance). | UCP600 18(a)(iii), UCP600 18(b), UCP600 30(a) |
| VR-042 | Goods and prices correspond with the credit | major | Commercial invoice | The invoice goods description must correspond with the credit; unit prices must match the proforma/credit. Wording differences are left to the examiner. | UCP600 18(c), ISBP821 C3 |
| VR-043 | Trade term as in the credit | major | Commercial invoice | The invoice must show the trade term of the credit. | UCP600 18(c), ISBP821 C8 |
| VR-044 | Shipped within the shipment period | critical | Bill of lading, Air waybill | The date of shipment (on-board / flight date) must not be later than the latest shipment date (44C) and must fall within any shipment period (44D: 'between ... and ...' includes both dates). A bank closure that extends the expiry date does not extend the latest shipment date. | UCP600 3, UCP600 20(a)(ii), UCP600 23(a)(iii), UCP600 29(c) |
| VR-045 | Ports / route as in the credit | critical | Bill of lading | Port of loading and port of discharge must be those stated in the credit ('any port in X' = a port in that country). When the credit names a place of taking in charge / final destination (44A / 44B), a multimodal transport document must show them (UCP 600 19(a)(iii)). | UCP600 20(a)(iii) |
| VR-046 | Consignee and notify party as required | major | Bill of lading | B/L made out 'to order of' the bank named in the credit and notifying the applicant. | UCP600 14(d), ISBP821 E12 |
| VR-047 | Clean, on board, freight and full set | critical | Bill of lading | Carrier named (not needed on a charter party B/L the credit accepts, UCP 600 22); clean (no clause declaring defective goods or packaging - the word 'clean' is not needed); on board, and not shipped on deck (UCP 600 26(a)); freight marked as the credit requires (prepaid, collect or 'payable as per charter party') or as the trade term implies; full set of originals issued as stated; the signatory's capacity (carrier, master, owner, charterer or named agent) shown - whether it is actually signed is VR-006. A copy B/L asked for by the credit is not examined under these original-document rules. | UCP600 20(a)(i), UCP600 20(a)(ii), UCP600 20(a)(iv), UCP600 22, UCP600 27, ISBP745 A6, ISBP821 E25 |
| VR-048 | Transport document type allowed | critical | Air waybill, Bill of lading | The transport document must be the kind the credit calls for (an air waybill does not satisfy a credit calling for ocean bills of lading, and vice versa). | UCP600 14(a), UCP600 19-25 |
| VR-050 | Insured amount and currency | critical | Insurance document | Cover in the currency of the credit for at least the percentage the credit requires. If it states none: 110% of the CIF/CIP value; if that value cannot be found from the documents, 110% of the greater of the amount drawn (draft) and the gross invoice value. | UCP600 28(f)(i), UCP600 28(f)(ii) |
| VR-051 | Cover effective by the shipment date | critical | Insurance document | The insurance document must be dated, or show cover effective, no later than the shipment date. | UCP600 28(e) |
| VR-052 | Risks, claims place and negotiability as required | major | Insurance document | Every risk named in the credit must be covered; claims payable where required; issued in negotiable form / endorsed when required. | UCP600 28(g), UCP600 28(h), ISBP821 K |
| VR-053 | Origin certificate as required | major | Certificate of origin | The certificate must certify the origin the credit requires, relate to the invoiced goods, be in the form the credit names (e.g. a CEPA / GSP / preferential certificate) and be issued by the entity the credit names. 'Chamber of Commerce' is also met by a Chamber of Commerce and Industry or similar chamber; if the credit names no issuer, any entity, including the beneficiary, may issue it. | UCP600 14(f), ISBP745 L1, ISBP745 L2, ISBP745 L3, ISBP745 L4, ISBP821 L |
| VR-054 | Inspection independent, before shipment, conforming | major | Inspection certificate | Issued by the party the credit names: an independent agency when the credit asks for one (then never the beneficiary); the beneficiary may issue it when the credit names the manufacturer / beneficiary or names no issuer. The certificate must state that the goods conform. Timing against shipment is checked by VR-071. | UCP600 14(f), ISBP821 Q |
| VR-055 | Draft drawn as required | major | Bill of exchange (draft) | Draft for the invoice value (never above the credit amount), at the tenor stated in the credit (42C), drawn on the bank named in the credit - never on the applicant - and marked as drawn under the credit. | UCP600 6(c), ISBP821 B |
| VR-065 | Invoice is not pro forma or provisional | critical | Commercial invoice | A credit calling for an invoice is met by any type of invoice (commercial, customs, tax, final, consular ...) and a document titled 'Invoice' also meets a call for a commercial invoice, but a provisional or pro forma invoice is never acceptable unless the credit allows it. | UCP600 18, ISBP745 C1 |
| VR-066 | Air waybill as required | critical | Air waybill | An air transport document must name the carrier, be signed by the carrier or a named agent, show the airports of departure and destination stated in the credit, and be the original for the consignor or shipper. | UCP600 23(a), ISBP745 A6 |
| VR-067 | Insurance issuer, form and route | critical | Insurance document | Issued and signed by an insurance company, underwriter or their agent; cover notes are not accepted; if issued in more than one original, all must be presented; cover at least from the place of shipment to the place of discharge stated in the credit (from the place of taking in charge to the final destination when the credit names them in 44A / 44B). | UCP600 28(a), UCP600 28(b), UCP600 28(c), UCP600 28(f)(iii) |
| VR-068 | Quantity within the allowed tolerance | major | Commercial invoice | 'About' or 'approximately' allows 10% more or less on the amount, quantity or unit price it qualifies. Otherwise a bulk quantity may vary by 5% (if the amount is not exceeded), but a quantity stated in packing units or individual items has no tolerance. There is no blanket 5%. | UCP600 30(a), UCP600 30(b) |
| VR-069 | Partial and instalment shipments | major | Commercial invoice | Partial drawings or shipments are allowed unless the credit prohibits them. If prohibited, the full quantity must be shipped (the amount may be up to 5% less) and all transport documents must show the same vessel and journey. If the credit sets instalments and one is missed, the credit ceases for that and every later instalment. | UCP600 30(c), UCP600 31, UCP600 32 |
| VR-071 | Pre-shipment event evidenced | major | Inspection certificate, Beneficiary certificate, Certificate of origin, Weight list | A certificate may be issued after shipment. But if the credit requires it to evidence an event before shipment (e.g. inspection before shipment), its title, content or date must show the event took place on or before the shipment date; if the credit says 'dated before shipment', its date must be. | ISBP745 A12, UCP600 14(d) |
| VR-072 | Certificate of origin parties | major | Certificate of origin | A consignee shown on the certificate of origin must not conflict with the consignee on the transport document. If the transport document is made out 'to order' or to a bank, the certificate may show the applicant or another party named in the credit, but not the beneficiary. The exporter or consignor may be someone other than the beneficiary. | ISBP745 L5, ISBP745 L6 |
| VR-073 | Shows the data the credit asks for | major | Commercial invoice, Packing list, Bill of lading, Air waybill, Insurance document, Certificate of origin, Inspection certificate, Bill of exchange (draft), Weight list, Beneficiary certificate | Where 46A says a document must show something (the applicant's IEC/GSTIN, the HS code, contract number, lot / cast / container / seal numbers, the vessel name or ETA, weighbridge weights, a warranty period ...), it must appear on that document, and as stated. | UCP600 14(d), ISBP745 A26, ISBP745 C2 |
| VR-074 | Issued by the party, and at the place, the credit names | major | Inspection certificate, Weight list, Packing list | A certificate the credit says is issued by the manufacturer / beneficiary must not come from a laboratory or surveyor; one 'issued by the same agency' as another must have the same issuer; one to be issued 'at the port of loading' must not show a survey at the port of discharge. | UCP600 14(f), ISBP745 A31, ISBP745 Q4 |
| VR-075 | Beneficiary's certificate evidences the action, in time | major | Beneficiary certificate | A beneficiary's certificate must certify that the required action has been done - a promise that it 'will be' done does not comply - and, where the credit sets a time ('within 2 days after shipment'), any date it gives for the action must fall within it. | UCP600 14(d), ISBP745 A12, ISBP745 P2 |
| VR-077 | Certificate results meet the credit's minimum content | major | Inspection certificate | Results on a quality / analysis / mill test certificate must not show a value below a minimum content stated in the credit (e.g. purity min 99.5 pct) - even if the certificate says the goods conform. Only high minimum contents (50 pct and over) are checked automatically. | UCP600 14(d), ISBP745 Q8 |
| VR-079 | Unit price as in the credit | major | Commercial invoice | Where the credit states a unit price (and not 'about' it), the invoice unit prices must be that price. | UCP600 18(c), UCP600 30(a), ISBP745 C3 |
| VR-080 | No data the credit forbids | major | Commercial invoice, Packing list, Bill of lading, Air waybill, Insurance document, Certificate of origin, Inspection certificate, Bill of exchange (draft), Weight list, Beneficiary certificate | Where the credit says a document must not show something ('the invoice must not include interest'), it must not appear on that document. | UCP600 14(d), ISBP745 A21 |

## Presentation

| ID | Rule | Severity | Applies to | What it checks | Reference |
|---|---|---|---|---|---|
| VR-049 | Presented in time, at the right place | critical | Documentary credit (MT700), LC application | The presentation must be made at the place of expiry on or before the expiry date. When an original transport document is presented, also within the presentation period after shipment (21 calendar days unless the credit states another period). If the last day falls on a day the bank is closed, it moves to the next banking day; the latest shipment date never moves. For a copy transport document the period applies only if the credit says so. Presentation date: the day the documents were received (in training mode, the draft's date). | UCP600 6(d), UCP600 14(c), UCP600 29(a), UCP600 29(c), ISBP745 A6 |
| VR-056 | All stipulated documents presented | major | Documentary credit (MT700), LC application | Every document listed in the credit's 'documents required' must be in the pack, in the number of originals and copies asked for (at least one original of each unless the credit accepts copies). Documents the credit does not ask for are disregarded, and so are conditions that no stipulated document has to evidence. | UCP600 14(g), UCP600 14(h), UCP600 17 |
| VR-057 | Original or copy as the credit requires | critical | Commercial invoice, Packing list, Bill of lading, Air waybill, Insurance document, Certificate of origin, Inspection certificate, Bill of exchange (draft), Weight list, Beneficiary certificate | At least one original of each stipulated document must be presented unless the credit asks only for copies. A copy transport document that the credit asks for is examined against the credit's terms and for conflicting data, not under the original-document rules of UCP 600 Arts. 19-25. | UCP600 17, ISBP745 A6 |
| VR-059 | Examination deadline (5 banking days) | minor | All documents | The bank has at most five banking days following the day of presentation to examine and decide. A refusal must be one notice that states the refusal, every discrepancy and what is done with the documents, sent by the close of the fifth banking day; asking the applicant for a waiver does not extend this. Weekends are skipped; public holidays must be checked by the examiner. | UCP600 14(b), UCP600 16(c), UCP600 16(d), UCP600 16(f) |

## Consistency across documents

| ID | Rule | Severity | Applies to | What it checks | Reference |
|---|---|---|---|---|---|
| VR-060 | Weights, packages and quantities agree | major | Commercial invoice, Packing list, Bill of lading, Air waybill, Insurance document, Certificate of origin, Inspection certificate, Bill of exchange (draft), Weight list, Beneficiary certificate | Gross/net weight, number of packages, total quantity and measurement must be the same on every document that shows them. | UCP600 14(d), ISBP821 A22 |
| VR-061 | References, container and vessel agree | major | Documentary credit (MT700), LC application, Proforma invoice, Import permit, Trade licence, Board resolution, Commercial invoice, Packing list, Bill of lading, Air waybill, Insurance document, Certificate of origin, Inspection certificate, Bill of exchange (draft), Weight list, Beneficiary certificate | Numbers quoted on one document (B/L, invoice, proforma, permit) must match the actual document; container and vessel must be the same everywhere; container numbers must pass the ISO 6346 check digit (made-up numbers usually fail it). | UCP600 14(d) |
| VR-062 | Parties consistent / no third-party documents | major | Packing list, Bill of lading, Air waybill, Insurance document, Bill of exchange (draft), Certificate of origin | The shipper / consignor / exporter on a document need not be the beneficiary (UCP 600 14(k)) unless the credit says third-party documents are not acceptable; a draft must be drawn by the beneficiary. The applicant must appear as notify party where shown. Abbreviations are equivalent to the full words. | UCP600 14(k), UCP600 14(l), ISBP745 A1, ISBP745 L6, 47A condition |
| VR-063 | Sanctions and high-risk screening | critical | Documentary credit (MT700), LC application, Proforma invoice, Import permit, Trade licence, Board resolution, Commercial invoice, Packing list, Bill of lading, Air waybill, Insurance document, Certificate of origin, Inspection certificate, Bill of exchange (draft), Weight list, Beneficiary certificate | Parties, vessel and ports on the document are screened against sanctions and high-risk lists. Any hit goes to compliance; it is never auto-cleared. | FATF R.6/R.7, OFAC / UN / EU / UK lists |
| VR-064 | Ports and origin do not conflict | major | Commercial invoice, Packing list, Bill of lading, Inspection certificate, Weight list, Beneficiary certificate | Ports and country of origin shown on a document must not conflict with the credit. Data is read in context: different wording alone is not a conflict. Where the credit states an origin, every document that mentions origin must agree with it, even if no certificate of origin is required. | UCP600 14(d), ISBP745 L7 |
| VR-076 | HS code as in the credit | major | Commercial invoice, Packing list, Bill of lading, Air waybill, Insurance document, Certificate of origin, Inspection certificate, Bill of exchange (draft), Weight list, Beneficiary certificate | An HS code shown on any document must not conflict with the HS code stated in the credit. | UCP600 14(d), ISBP745 A23 |
| VR-078 | Goods data does not conflict with the credit | major | Commercial invoice, Packing list, Bill of lading, Air waybill, Insurance document, Certificate of origin, Inspection certificate, Bill of exchange (draft), Weight list, Beneficiary certificate | Specification data a document repeats from the goods description (a mix ratio such as 80:20, a minimum or maximum content) must be the same as in the credit. | UCP600 14(d), UCP600 18(c), ISBP745 C3 |
| VR-081 | Bulk quantity agrees across documents | major | Commercial invoice, Packing list, Bill of lading, Air waybill, Insurance document, Certificate of origin, Inspection certificate, Bill of exchange (draft), Weight list, Beneficiary certificate | A bulk quantity (in tonnes or kilograms, as in the credit) shown on the invoice must be the one on the transport document, and other documents must not show a different quantity of the goods. | UCP600 14(d), ISBP745 C2, ISBP745 L3 |

## Manual checks by document type

Shown on every document's detail page under *Check manually*.

### Documentary credit (MT700)
- **MT700 matches the bank's record** - Compare with the credit in the trade-finance system (issued / received over SWIFT, same reference and session). *Source: Trade finance system / SWIFT Alliance (internal).*
- **Amendments applied** - Check for MT707 amendments accepted by the beneficiary and apply them before examining. *Source: Trade finance system (internal).*

### LC application
- **Original, not a copy** - Inspect the paper / digital original; check original stamps, watermark, security paper or the digital signature certificate.
- **Signature / stamp genuine** - Compare with the specimen signature on file, or confirm with the issuer by a channel you obtained independently (not contact details printed on the document).
- **Applicant signatures vs signature card** - Verify both signatures against the bank's signature verification system. *Source: Core banking signature verification (internal).*
- **Credit limit and margin** - Confirm the sanctioned limit and margin before issue. *Source: Core banking / limits system (internal).*

### Proforma invoice
- **Original, not a copy** - Inspect the paper / digital original; check original stamps, watermark, security paper or the digital signature certificate.
- **Signature / stamp genuine** - Compare with the specimen signature on file, or confirm with the issuer by a channel you obtained independently (not contact details printed on the document).
- **Seller is a genuine exporter** - Check the exporter's registration (IEC / GSTIN for India) and legal-entity data. *Source: India: DGFT IEC lookup, GST public taxpayer search; global: GLEIF LEI API.*
- **Prices are market-plausible** - Compare unit prices with market / historical prices for the HS code. *Source: Trade statistics (UN Comtrade) or internal price database.*

### Import permit
- **Original, not a copy** - Inspect the paper / digital original; check original stamps, watermark, security paper or the digital signature certificate.
- **Signature / stamp genuine** - Compare with the specimen signature on file, or confirm with the issuer by a channel you obtained independently (not contact details printed on the document).
- **Permit exists and is in force** - Look up the permit number with the issuing trade / customs authority. *Source: UAE: Dubai Trade / customs portal; issuing ministry e-services.*

### Trade licence
- **Original, not a copy** - Inspect the paper / digital original; check original stamps, watermark, security paper or the digital signature certificate.
- **Signature / stamp genuine** - Compare with the specimen signature on file, or confirm with the issuer by a channel you obtained independently (not contact details printed on the document).
- **Licence registered and active** - Look up the licence number on the licensing authority's public register. *Source: Dubai: Department of Economy & Tourism business licence enquiry; other emirates' DED portals.*
- **Owners match KYC records** - Compare owners and managers with the customer KYC / UBO file. *Source: Bank KYC system (internal).*

### Board resolution
- **Original, not a copy** - Inspect the paper / digital original; check original stamps, watermark, security paper or the digital signature certificate.
- **Signature / stamp genuine** - Compare with the specimen signature on file, or confirm with the issuer by a channel you obtained independently (not contact details printed on the document).
- **Resolution properly passed** - Check against the memorandum/articles: quorum, who may pass it, certification. *Source: Company constitutional documents on file.*

### Commercial invoice
- **Original, not a copy** - Inspect the paper / digital original; check original stamps, watermark, security paper or the digital signature certificate.
- **Signature / stamp genuine** - Compare with the specimen signature on file, or confirm with the issuer by a channel you obtained independently (not contact details printed on the document).
- **Goods description corresponds** - Read the description against the credit; wording may differ but must not conflict.

### Bill of lading
- **Original, not a copy** - Inspect the paper / digital original; check original stamps, watermark, security paper or the digital signature certificate.
- **Signature / stamp genuine** - Compare with the specimen signature on file, or confirm with the issuer by a channel you obtained independently (not contact details printed on the document).
- **B/L and container exist with the carrier** - Track the B/L / booking and container number with the carrier. *Source: Carrier track & trace (DCSA Track & Trace API standard), or the eBL platform if electronic.*
- **Vessel really sailed that route** - Check the vessel's IMO number, flag and AIS position history around the on-board date and ports. *Source: IMO GISIS; AIS data providers (e.g. MarineTraffic, Spire, Lloyd's List Intelligence).*

### Air waybill
- **Original, not a copy** - Inspect the paper / digital original; check original stamps, watermark, security paper or the digital signature certificate.
- **Signature / stamp genuine** - Compare with the specimen signature on file, or confirm with the issuer by a channel you obtained independently (not contact details printed on the document).
- **AWB exists with the airline** - Track the AWB number (3-digit airline prefix + serial) with the airline. *Source: Airline cargo tracking / IATA ONE Record-enabled systems.*

### Insurance document
- **Original, not a copy** - Inspect the paper / digital original; check original stamps, watermark, security paper or the digital signature certificate.
- **Signature / stamp genuine** - Compare with the specimen signature on file, or confirm with the issuer by a channel you obtained independently (not contact details printed on the document).
- **Certificate issued by a licensed insurer** - Confirm the certificate number with the insurer and that the insurer is licensed. *Source: Insurer verification desk/portal; India: IRDAI list of insurers.*

### Certificate of origin
- **Original, not a copy** - Inspect the paper / digital original; check original stamps, watermark, security paper or the digital signature certificate.
- **Signature / stamp genuine** - Compare with the specimen signature on file, or confirm with the issuer by a channel you obtained independently (not contact details printed on the document).
- **Certificate registered by the chamber** - Verify the certificate number (or QR code) on the chamber's e-CO portal. *Source: Issuing chamber e-CO verification; India: DGFT e-CoO platform for preferential COs.*

### Packing list
- **Original, not a copy** - Inspect the paper / digital original; check original stamps, watermark, security paper or the digital signature certificate.
- **Signature / stamp genuine** - Compare with the specimen signature on file, or confirm with the issuer by a channel you obtained independently (not contact details printed on the document).
- **Marks and numbers** - Compare shipping marks / crate numbers with the B/L and inspection report.

### Weight list
- **Original, not a copy** - Inspect the paper / digital original; check original stamps, watermark, security paper or the digital signature certificate.
- **Signature / stamp genuine** - Compare with the specimen signature on file, or confirm with the issuer by a channel you obtained independently (not contact details printed on the document).

### Inspection certificate
- **Original, not a copy** - Inspect the paper / digital original; check original stamps, watermark, security paper or the digital signature certificate.
- **Signature / stamp genuine** - Compare with the specimen signature on file, or confirm with the issuer by a channel you obtained independently (not contact details printed on the document).
- **Certificate issued by the agency** - Verify the certificate number with the inspection company. *Source: Inspection company verification portal (e.g. SGS, Bureau Veritas, Intertek).*

### Beneficiary certificate
- **Original, not a copy** - Inspect the paper / digital original; check original stamps, watermark, security paper or the digital signature certificate.
- **Signature / stamp genuine** - Compare with the specimen signature on file, or confirm with the issuer by a channel you obtained independently (not contact details printed on the document).

### Bill of exchange (draft)
- **Original, not a copy** - Inspect the paper / digital original; check original stamps, watermark, security paper or the digital signature certificate.
- **Signature / stamp genuine** - Compare with the specimen signature on file, or confirm with the issuer by a channel you obtained independently (not contact details printed on the document).
- **Drawer's signature and endorsement** - Check the drawer signs as on the invoice and any endorsement chain is complete.
