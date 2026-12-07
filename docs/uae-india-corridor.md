# UAE–India corridor: documents to verify and where to verify them

Research as of **3 Dec 2026**. This builds on [verification-sources.md](verification-sources.md), which stays the
generic list. Every source below must be re-confirmed with the issuer (availability, terms, data-sharing approval)
before integration. Confidence: **H** = official page; **M** = official but partial, or reliable secondary;
**L** = secondary / conflicting. "Unconfirmed" = not found on an official page.

## 1. Bottom line

- The rule engine (UCP 600 / ISBP 821, 50 verification rules) is corridor-neutral and largely reusable. What is
  missing for this corridor is (a) the **corridor documents** themselves, (b) the **identifiers** that make
  external verification possible, and (c) the **connector layer** - today every external check is a manual
  instruction.
- **Very few official machine-to-machine verification APIs exist on either side.** Plan for four tiers:

| Tier | Meaning | Examples |
|---|---|---|
| **A - Cryptographic / offline** | Verify a signature or signed QR locally; no data leaves the bank | India GST e-invoice signed QR (IRP public key); Indian DSC/eSign (CCA root); UAE PASS signatures (Acrobat / API); LEI checksum + GLEIF |
| **B - Official API** | Contract / registration needed | DGFT CoO Verification API (Open API, Sep 2026); API Setu IEC API; GSTN public API via a GSP; Protean PAN OPV; UAE PASS signature-verification API; GLEIF (open); carrier DCSA T&T; AIS providers |
| **C - Public portal (manual, often CAPTCHA)** | Examiner looks up and records the result; **do not scrape** CAPTCHA portals | ICEGATE document status; MCA master data; Udyam; FSSAI FoSCoS; BIS HUID; UAE NER (growth.gov.ae); DET / DUL QR; ADDED TAHAQAQ; FTA TRN check; CBUAE register; Dubai Chambers document verification; UAE Verify; MoIAT open data |
| **D - Issuer / authority contact or bank-only data** | Confirmation by an independently-sourced channel, or data only an AD bank sees | RBI EDPMS/IDPMS, e-BRC (AD bank only); Dubai Customs / ATLP declarations; MoET CEPA-CoO verify (for customs authorities); ePhyto (NPPO-to-NPPO); KP certificates (KP authorities); insurer certificate desks |

## 2. Documents by flow

### 2a. India exporter → UAE importer (export LC confirmed/negotiated in India, or UAE import LC)

| Document | Issued by | Verify with | Tier | Conf |
|---|---|---|---|---|
| Commercial invoice (GST **e-invoice with IRN**, supply type EXPWP / EXPWOP) | Exporter, registered on the IRP | Verify the **signed QR JWT** against the IRP public key; then cross-check GSTIN, invoice no./date, value, HSN and the ExpDtls block (port, shipping-bill no./date) | A | M |
| Exporter identity: **IEC** | DGFT | API Setu "Importer-Exporter Details" API (partner registration; confirm it is live) / DGFT "View any IEC" | B / C | M |
| **GSTIN** | GSTN | GSTN public Search-Taxpayer API via a licensed GSP; public portal | B / C | H/M |
| **PAN**, **CIN/LLPIN** and directors | Income Tax (Protean OPV) / MCA | Protean OPV (approved entities only, no sub-licensing); MCA master data portal (no official API) | B / C | H/M |
| **LEI** (RBI: required for FEMA transactions ≥ ₹50 crore; report it whenever the entity has one) | LEIL India / any LOU | GLEIF REST API (free, open) | A/B | H |
| **Shipping Bill + Let Export Order** | CBIC ICEGATE | ICEGATE Public Enquiry 2.0 (port + SB no. + date); AD bank sees it in **EDPMS** | C / D | M |
| Bill of lading / sea waybill / AWB | Carrier / airline | Carrier DCSA Track & Trace; eBL platform title registry; AIS for vessel/voyage; IMO GISIS | B | (existing doc) |
| **Preferential CoO under India–UAE CEPA** (also non-preferential CoOs from EPCs/chambers) | DGFT eCoO platform (coo.dgft.gov.in on Trade Connect) | **QR on the eCoO**; "Verify Certificate" on Trade Connect; **DGFT Open API - Certificate Verification API** (launched Sep 2026; credentials + IP whitelisting) | A/B | M |
| Insurance certificate | Indian insurer | IRDAI registered-insurer list (insurer licensed) + insurer certificate desk (certificate genuine) | C / D | M |
| **Inward remittance / e-BRC** (post-shipment, for collections and realisation tracking) | AD bank → DGFT e-BRC | Bank's own IRM data; e-BRC via DGFT (bank / exporter access only) | D | M |
| Inspection certificate | SGS / BV / Intertek etc. | Agency verification portal | C | (existing doc) |

### 2b. UAE exporter → India importer (Indian import LC; CEPA preference claimed in India)

| Document | Issued by | Verify with | Tier | Conf |
|---|---|---|---|---|
| UAE **trade licence** (mainland / free zone) | DET Dubai, ADDED/ADRA, SEDD, free-zone authorities; federal record in MoET **NER ("Growth")** | growth.gov.ae search; **Dubai Unified Licence QR**; TAMM TAHAQAQ (Abu Dhabi); free-zone directories (per zone, unconfirmed). No official API found | C | M |
| **TRN** (15 digits) | FTA (EmaraTax) | FTA public TRN check (CAPTCHA, no API; URL reportedly changing) | C | L |
| Commercial invoice (UAE **e-invoicing**: voluntary from 1 Jul 2026; mandatory go-live 1 Jan 2027 for revenue ≥ AED 50m, 1 Jul 2027 for the rest; Peppol PINT-AE) | Seller via an Accredited Service Provider | No buyer-side authenticity check found yet; once live, ask the bank's / client's ASP for Peppol delivery evidence | (D) | M |
| **CEPA preferential CoO (UAE origin)** | UAE MoET | MoET "Verify Certificate of Origin Data" e-service (aimed at importing-country customs; login). Indian Customs verifies UAE CoOs with **QR + password** (CBIC Instruction 11/2024) | C / D | H/M |
| Non-preferential CoO | Dubai Chambers / Abu Dhabi Chamber etc. | Dubai Chambers "Document Verification" (returns the registered copy); other chambers unconfirmed | C | M |
| Export declaration / exit certificate | Dubai Customs (Mirsal 2) / Abu Dhabi Customs (ATLP) | No public third-party check found; obtain from the exporter or customs broker and confirm through the issuer | D | L |
| MOFA attestation, documents on UAE Verify | MOFA / TDRA | MOFA digital attestation (reference + date); **UAE Verify** QR/hash check | C | M/H |
| UAE PASS-signed PDFs | TDRA | UAE PASS **signature verification API** (onboarded service providers); Acrobat; only signatures < 3 years old can be validated | A/B | H |
| Indian import side: **Bill of Entry** | CBIC ICEGATE | ICEGATE enquiry; AD bank sees it in **IDPMS** (import payment ↔ BoE matching) | C / D | M |
| Indian importer IEC / GSTIN / LEI | as in 2a | as in 2a | A/B | |

### 2c. Applicant / beneficiary KYC (both directions)

Already modelled for UAE applicants (trade licence, board resolution, import permit). Add the Indian equivalents:
IEC, GSTIN, PAN, CIN/LLPIN (+ MCA director list), Udyam (MSME, for priority-sector / ECGC-related limits),
LEI, and authorised-signatory board resolution. Banks named on documents: **SWIFTRef** BIC, **CBUAE** register
(licensed UAE banks and insurers; web + monthly PDF, no API), RBI list of AD banks.

### 2d. Goods-specific documents (only when the LC or the goods call for them)

| Goods | Document | Issuer → verification | Tier | Conf |
|---|---|---|---|---|
| Agri / plant products | Phytosanitary certificate (ePhyto) | NPPO India (PQMS) → IPPC ePhyto hub, government-to-government only; UAE MoCCAE hub participation unconfirmed | D | M/L |
| Food / marine / egg / dairy | Health certificate | Export Inspection Council (e-cert; public QR unconfirmed); FSSAI licence via FoSCoS search | C/D | L/M |
| Meat (buffalo meat is a large flow) | Halal certificate | India: **i-CAS Halal** (QCI) register of certified units, mandatory for UAE since 16 Oct 2024; APEDA abattoir list. UAE: **MoIAT** halal open data + approved certification bodies | C | M |
| Regulated consumer / industrial products into UAE | ECAS / Emirates Quality Mark conformity certificate | MoIAT open-data product-conformity list | C | M |
| Rough diamonds | Kimberley Process certificate | GJEPC (India), UAE KP Office at DMCC; authority-to-authority only | D | M |
| Gold / jewellery | UAE Good Delivery bar docs; CEPA gold TRQ (imports via IIBX / IFSCA); BIS HUID for jewellery | IIBX / DGFT TRQ allotment; BIS Care "Verify HUID". Sources disagree on whether the TRQ route is in use in 2026 (IFSCA Jun 2026 circular vs. "virtually closed") | C/D | M |
| Dual-use / strategic | India **SCOMET** authorisation (DGFT "Verify Document"); UAE **EOCN** strategic-goods permit (lookup unconfirmed) | C/D | M/L |

## 3. Screening lists to add for this corridor

The code mentions OFAC / UN / EU / UK / India MHA. Add:
- **UAE Local Terrorist List** from the Executive Office for Control & Non-Proliferation (EOCN; uaeiec.gov.ae list
  download + Notification Alert System). This is **mandatory for UAE-licensed banks**, with freezing required within
  24 hours.
- **India MHA UAPA schedules** (s.51A orders) and the **UNSC 1267/1988 lists**, which are mandatory under the RBI KYC
  Master Direction.
- Make list freshness auditable, with the version and download time recorded per screening (the
  `sanction_list_versions` hook already exists).
- STR / goAML (UAE FIU) and FIU-IND reporting are outbound obligations, not verification. Keep them in compliance
  workflows.

## 4. Legal points that change the checks

- **Electronic B/L:**
  - **UAE:** Federal Decree-Law 46/2021 removes the exclusion for negotiable instruments, and the Maritime Law
    reportedly permits eBLs. ADGM is described as MLETR-aligned. Confidence M.
  - **India:** the Bills of Lading Act 2025 (in force 10 Sep 2025) does **not** clearly recognise eBLs. The draft
    Digital Trade Facilitation Bill 2026 would. Confidence L–M.
  - **Treat an eBL presented in India with caution** and confirm through the eBL platform's title registry.
- **INR–AED settlement:** the RBI–CBUAE Local Currency Settlement framework (MoU July 2023) lets credits be
  denominated in INR or AED. The currency rules already handle INR and AED; also check that the LC currency matches
  the e-invoice / IRM currency.
- **Corridor platforms (not usable yet):**
  - **Bharat Trade Net** (re-announced in Budget 2026-27) is not live.
  - The **India–UAE Virtual Trade Corridor / MAITRI** (ICEGATE / ULIP ↔ UAE) and the **CBIC–Abu Dhabi Customs
    Trusted Digital Trade Corridor** are both still at pilot stage, with no public access.
  - Watch both, because they could become the best source of truth for shipping bills, bills of entry and
    certificates of origin.

## 5. Gaps in this codebase

1. **Missing identifiers in `packages/py-domain/src/te_domain/documents.py`.**
   - **Exporter / importer:** add `iec`, `gstin`, `pan`, `cin`, `lei` and `trn`.
   - **Trade licence:** add `licensing_authority` and `licence_qr`.
   - **Invoice:** add `irn`, `signed_qr`, `ack_no` and `export_supply_type`.
   - **Certificate of origin:** add `preferential` / `agreement` (CEPA), `origin_criterion`, `hs_code`,
     `issuing_authority` and `verification_qr`.
   - **Bill of lading:** add `imo_number`, `booking_number`, `is_electronic` and `ebl_platform`.
   - **Insurer:** add `licence_no`.
2. **Missing document types** (DocType, model, extraction prompt and rules for each):
   - Customs and payments: shipping bill, bill of entry, e-BRC / inward remittance advice.
   - Goods certificates: phytosanitary certificate, health certificate, halal certificate, Kimberley Process
     certificate, conformity certificate.
   - Beneficiary certificate and weight list currently have no models of their own.
3. **Missing corridor rules.** Each of these can be checked inside the document pack, with no external call:
   - GSTIN format and checksum.
   - The PAN inside the GSTIN matches the PAN.
   - IEC = PAN for post-2018 IECs.
   - TRN format.
   - LEI (ISO 17442) checksum.
   - IRN QR signature valid, and the IRN data matches the printed invoice.
   - Shipping-bill number/date on the e-invoice = the shipping bill = the B/L shipper and port.
   - CEPA CoO origin criterion and HS code consistent with the invoice.
   - CEPA CoO issued by DGFT / MoET and not by a chamber.
   - Exporter on the CoO = the IEC holder.
   - Validity periods of the halal and phytosanitary certificates against the shipment date.
4. **No connector framework.** `verification-sources.md` describes `verify(document) -> results`, but nothing
   implements it. Build it with:
   - Per-tenant enablement.
   - Data minimisation, sending identifiers only.
   - Logging of every external call to the hash-chained audit log.
   - Caching with a TTL.
   - A fallback to a *manual* result when a connector is down, never a silent pass.
   - A "portal check recorded by the examiner" result type, which records who checked what and when, with a
     screenshot attachment.
5. **Manual checks in `manual.py` need corridor wording.**
   - Replace "Dubai Trade / customs portal" and the generic DED wording with the specific sources above: NER, DUL QR,
     TAHAQAQ, the MoET CEPA-CoO verify service, the DGFT CoO verify service and ICEGATE enquiry.
   - Add new checks for the IRN QR, the shipping bill and EDPMS / IDPMS.
6. **Production work unrelated to the corridor, still open per the README:**
   - OIDC login.
   - Per-tenant KMS.
   - Retention jobs.
   - Accuracy measured on real-model, anonymised presentations.
   - ISBP 821 paragraph numbers signed off against the licensed ICC text.
   - **Data residency**, which is now a two-country question:
     - The RBI payment-data localisation directive applies to the Indian side.
     - UAE banks need CBUAE outsourcing approval and, where relevant, compliance with the UAE PDPL.

## 6. Suggested build order (most risk removed per unit of effort)

1. **Corridor identifiers + offline checks.** Add the identifier fields and the in-pack rules from Gap 3. Add
   offline verification of the GST e-invoice signed QR and of DSC / UAE PASS PDF signatures, and an LEI lookup
   against GLEIF. None of this needs a commercial contract.
2. **Connector framework.** Build it and start with GLEIF and the DGFT CoO Verification API, then add carrier DCSA
   Track & Trace.
3. **Contracted APIs.** Add the GSP (GSTIN public API), API Setu (IEC) and Protean OPV (PAN, only if the bank is an
   approved entity). Add an AIS provider for vessel checks.
4. **Corridor documents and screening.** Add the shipping bill and bill of entry document types and the EDPMS /
   IDPMS hook (from the bank's own systems). Add the UAE Local Terrorist List and the MHA / UN lists.
5. **Goods modules,** driven by the client book: halal and meat, ePhyto and food, Kimberley Process and gold.
6. **Issuer engagements.** Ask for machine access where only a portal exists today: MoET (NER and CEPA-CoO data), FTA
   (TRN), Dubai Customs / Dubai Trade and ATLP (declaration status), EOCN (machine-readable list), and CBIC
   (ICEGATE bank access, MAITRI).

## 7. Open items to confirm directly with issuers

- **Live status of APIs:**
  - Is the API Setu IEC API live? The public spec dates from 2021.
  - Where is the official IRP public-key URL, and how often do the keys rotate?
  - Does a live DGFT ↔ MoET CEPA-CoO data exchange exist?
  - Does DGFT "Verify Document" cover e-BRCs and SCOMET authorisations?
- **Lookups and access:**
  - Which URL does the FTA TRN check use now?
  - Do the free zones offer per-zone licence lookups?
  - Can a bank access the Dubai Customs and ATLP declaration checks?
- **Legal and platforms:**
  - Is the UAE on the IPPC ePhyto hub?
  - What does the Indian Bills of Lading Act 2025 say about eBLs? Read the full text; India Code was unreachable
    during this research.
  - What is the go-live date for MAITRI / the Virtual Trade Corridor?
