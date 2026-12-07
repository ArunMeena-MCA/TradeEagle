# SWIFT MT700 tag mapping

Generated from `te_domain.swift_mt700.MT700_TAGS` by `scripts/export_rulebook.py`; do not edit by hand.

An issued credit uploaded as a `.txt` SWIFT MT700 (FIN block `{4: ... -}` or a printed copy with
`:20:` / `20: Documentary Credit Number:` lines) is read by a **deterministic parser**, not the LLM. Each tag
fills the fields of the *Documentary credit (MT700)* document below; every value keeps the text line it came
from, so the viewer highlights it. The MT700 is the **source of truth** for the pack: every cross-document
rule compares the other documents with these values. With no MT700 the LC application is used instead.

- Letter options (`41a`, `42a`, `51a`, `53a`, `57a`, `58a`) accept any option letter (A = BIC, D = name and
  address). A BIC is kept but never compared as a bank name.
- MT701 continuations `45B` / `46B` / `47B` are appended to `45A` / `46A` / `47A`.
- Formats: dates `YYMMDD`; `32B` currency + amount with a comma decimal (`USD28000,00`); `39A` `nn/nn`.
- Header: block 1 sender (logical terminal → BIC) = issuing bank; block 2 receiver = advising bank.
- Rule VR-018 checks the message: mandatory tags present, formats readable, `44C` xor `44D`, `42C` with `42a`
  (or `42M` / `42P` alone), `41a` BY value, `40A` irrevocable, `40E` UCP. VR-021 compares the LC application
  with the MT700 (credit issued as applied for).
- Amendments (MT707) are not applied automatically: a manual check asks the examiner to apply them.

| Tag | Field name | M/O | Model fields | Used for validation |
|---|---|---|---|---|
| 27 | Sequence of Total | M | `sequence_of_total` | Completeness (all MT701 parts present) |
| 40A | Form of Documentary Credit | M | `form_of_credit` | Irrevocable / transferable - transferred-credit rules for the invoice issuer (UCP 38) |
| 20 | Documentary Credit Number | M | `document_number`, `lc_number_reference` | Credit number quoted on every shipment document (VR-010) and on the draft (VR-055) |
| 23 | Reference to Pre-Advice | O | `pre_advice_reference` | Information |
| 31C | Date of Issue | M | `issue_date` | LC dates coherent (VR-020); KYC documents valid / board resolution passed before issue |
| 40E | Applicable Rules | M | `applicable_rules` | Confirms UCP 600 applies (VR-018) |
| 31D | Date and Place of Expiry | M | `expiry_date`, `expiry_place` | Presentation by expiry, at the place of expiry (VR-049) |
| 51a | Applicant Bank | O | `applicant_bank` | Information |
| 50 | Applicant | M | `applicant_name`, `applicant_address` | Invoice made out to the applicant (VR-040), notify party (VR-046/062), licence/permit holder (KYC) |
| 59 | Beneficiary | M | `beneficiary_account`, `beneficiary_name`, `beneficiary_address` | Invoice issuer (VR-040), shipper/exporter/drawer (VR-062), screening (VR-063) |
| 32B | Currency Code, Amount | M | `currency`, `amount` | Invoice and draft within the credit amount and currency (VR-041/055), insurance base (VR-050) |
| 39A | Percentage Credit Amount Tolerance | O | `tolerance` | Upper limit of the drawing; lower limit when partial drawings are prohibited (VR-041/069) |
| 39C | Additional Amounts Covered | O | `additional_amounts` | Information for the examiner |
| 41a | Available With ... By ... | M | `available_with`, `available_by` | Nominated bank and type of availability (sight, acceptance, negotiation, deferred, mixed) |
| 42C | Drafts at ... | O | `drafts_at` | Draft tenor (VR-055); a draft becomes a required document |
| 42a | Drawee | O | `drawee` | Draft drawn on this bank (VR-055) |
| 42M | Mixed Payment Details | O | `mixed_payment_details` | Information for the examiner |
| 42P | Negotiation/Deferred Payment Details | O | `deferred_payment_details` | Information for the examiner |
| 43P | Partial Shipments | O | `partial_shipments` | Partial shipments / drawings (VR-069) |
| 43T | Transhipment | O | `transhipment` | Transhipment clauses on the transport document |
| 44A | Place of Taking in Charge/Dispatch from .../Place of Receipt | O | `place_of_receipt` | Multimodal / receipt place on the transport document |
| 44E | Port of Loading/Airport of Departure | O | `port_of_loading` | B/L and AWB ports (VR-045/066), insurance route (VR-067), other documents (VR-064) |
| 44F | Port of Discharge/Airport of Destination | O | `port_of_discharge` | B/L and AWB ports (VR-045/066), insurance route (VR-067), other documents (VR-064) |
| 44B | Place of Final Destination/For Transportation to.../Place of Delivery | O | `place_of_delivery` | Multimodal / delivery place on the transport document |
| 44C | Latest Date of Shipment | O | `latest_shipment_date` | Shipped on time (VR-044); LC dates coherent (VR-020) |
| 44D | Shipment Period | O | `shipment_period` | Shipment within the period (examiner) |
| 45A | Description of Goods and/or Services | O | `goods_description`, `incoterm`, `incoterm_place`, `country_of_origin`, `proforma_reference` | Invoice goods, unit prices and trade term (VR-042/043), quantity tolerance (VR-068), origin (VR-053/064), proforma (VR-023-025) |
| 46A | Documents Required | O | `documents_required`, `insurance_coverage_pct` | All stipulated documents, originals/copies (VR-056/057), signatures (VR-006), B/L consignee and freight (VR-046/047), insurance cover (VR-050/052), CO issuer/form (VR-053), certificates (VR-071) |
| 47A | Additional Conditions | O | `additional_conditions` | Third-party documents (VR-062), transferable, instalments (VR-069) and other conditions |
| 49G | Special Payment Conditions for Beneficiary | O | `special_payment_conditions_beneficiary` | Information for the examiner |
| 49H | Special Payment Conditions for Bank Only | O | `special_payment_conditions_bank` | Information for the examiner |
| 71D | Charges | O | `charges` | Information (deducted charges on the draft / invoice) |
| 48 | Period for Presentation in Days | O | `presentation_period_days`, `presentation_period` | Presentation period after shipment, default 21 days (VR-049) |
| 49 | Confirmation Instructions | M | `confirmation_instructions` | Information |
| 58a | Requested Confirmation Party | O | `requested_confirmation_party` | Information |
| 53a | Reimbursing Bank | O | `reimbursing_bank` | Information |
| 78 | Instructions to the Paying/Accepting/Negotiating Bank | O | `instructions_to_bank` | Information for the examiner |
| 57a | 'Advise Through' Bank | O | `advise_through_bank` | Information |
| 72Z | Sender to Receiver Information | O | `sender_to_receiver_info` | Information |
