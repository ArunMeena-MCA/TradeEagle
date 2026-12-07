# Use Cases 5–9

> **Citation convention.** Rules cite UCP 600 by article and sub-article (e.g. `UCP600 Art.18(c)`) and ISBP 821 by section letter and paragraph (e.g. `ISBP821 C3`). ISBP paragraph numbers in this plan are indicative. The domain expert confirms every exact paragraph against the licensed ICC text when writing the rule catalogue (Task 5.3).

---
### Usecase 5: Rules engine & discrepancy detection
**Goal:** Detect discrepancies with deterministic rules for all hard checks, and LLM-assisted semantic checks with retrieved rule text, producing an explainable, cited, severity-ranked discrepancy report.
**Tech used:** `py-rules` (Python), GoRules Zen engine (`zen-engine`) for decision tables, `python-dateutil`, `holidays` + bank holiday calendars, `workalendar`, pgvector, LLMGateway, pytest + Hypothesis
**Depends on:** UC3, UC4

- **Task 5.1: Rule framework**
  - Description: A small framework for declaring rules with metadata, inputs, applicability and evaluation that returns structured findings. No rule touches the DB directly.
  - Inputs / Outputs: `CheckContext` (LC version + confirmed conditions + documents + extracted fields + tenant config) / `Finding[]`.
  - Implementation notes:
    ```python
    @rule(
      id="INV-CURRENCY", version=1, category="invoice", kind="deterministic",
      refs=[Ref("UCP600", "18(a)(iii)"), Ref("ISBP821", "C?")],   # para confirmed in 5.3
      applies_when=lambda ctx: ctx.has_doc("commercial_invoice"),
      default_severity="major", waivable=True)
    def invoice_currency(ctx: CheckContext) -> Iterable[Finding]:
        for inv in ctx.docs("commercial_invoice"):
            cur = inv.f("total_amount.currency")
            if cur.value and cur.value != ctx.lc.currency:
                yield Finding.discrepancy(
                    message=f"Invoice currency {cur.value} differs from LC currency {ctx.lc.currency}",
                    evidence=[cur.evidence(), ctx.lc.evidence("32B")])
    ```
    Registry, dependency tracking (which fields each rule read, so field edits re-run only dependent rules), execution in < 1 s for a typical set, pure functions, deterministic ordering. Rules declare `requires_fields` and emit `not_evaluable` (not a pass) when inputs are missing or unverified.
  - Acceptance criteria: 100% of rules have ≥ 1 ref, a test file and a default severity (CI check). Full rule run on a 10-document set in < 1 s. Field edit re-runs only dependent rules.
  - Estimate: 3

- **Task 5.2: Finding / discrepancy model**
  - Description: The canonical discrepancy object used by workbench, portal, reports, MT734 and analytics.
  - Inputs / Outputs: rule output / `discrepancies` rows.
  - Implementation notes: Fields: `rule_id, rule_version, kind (deterministic|semantic|manual), status (open|accepted|rejected|edited|waived|resolved), severity (critical|major|minor|info), title, message, examiner_text (MT734-ready, ≤ 50 chars/line), refs[], evidence[] {document_id, field_path, page, bbox, value}, lc_field (e.g. "46A item 2"), confidence, llm_call_id?, created_by (system|user)`. Severity guide: critical = non-waivable/would fail payment (late presentation, expired LC, over-drawing beyond tolerance); major = UCP discrepancy; minor = ISBP-acceptable but worth noting, typo-level; info = advisory.
  - Acceptance criteria: Every finding renders with ≥ 1 evidence location and ≥ 1 reference. MT734 text ≤ 50 chars/line generated for every major/critical finding.
  - Estimate: 2

- **Task 5.3: Top-50 rule catalogue (domain spec)**
  - Description: The domain expert writes the specification of the 50 most frequent discrepancies (from bank discrepancy statistics and ICC surveys), with the exact UCP/ISBP references, positive and negative examples, and severity. Developers implement from this spec.
  - Inputs / Outputs: domain expertise / `rules/catalogue.yaml` (id, title, refs, logic in plain English, examples, severity, waivable, deterministic vs semantic).
  - Implementation notes: Initial catalogue (refine with the expert):

    | # | Rule ID | Check | Primary ref | Kind |
    |---|---|---|---|---|
    | 1 | PRES-LATE | Presented > 48 period (default 21 days) after shipment date | UCP 14(c), 48 | Det |
    | 2 | LC-EXPIRED | Presentation after expiry (31D), with Art. 29 bank-closure extension | UCP 6(d)(e), 29 | Det |
    | 3 | SHIP-LATE | Shipment/on-board date after 44C or outside 44D | UCP 3, 20(a)(ii) | Det |
    | 4 | INV-AMOUNT-EXCEEDS | Invoice > LC amount (+39A tolerance, available balance) | UCP 18(b), 30 | Det |
    | 5 | DRAFT-AMOUNT | Draft amount ≠ invoice/drawing or > LC | ISBP B | Det |
    | 6 | INV-CURRENCY | Invoice currency ≠ LC currency | UCP 18(a)(iii) | Det |
    | 7 | INV-APPLICANT | Invoice not made out in applicant's name | UCP 18(a)(ii) | Det+fuzzy |
    | 8 | INV-ISSUER | Invoice not issued by beneficiary | UCP 18(a)(i) | Det+fuzzy |
    | 9 | INV-GOODS-DESC | Invoice goods description doesn't correspond with 45A | UCP 18(c) | Semantic |
    | 10 | DOC-GOODS-CONFLICT | Goods description on other docs conflicts with LC | UCP 14(e) | Semantic |
    | 11 | QTY-TOLERANCE | Quantity outside 39A/"about"/5% rule | UCP 30(a)(b) | Det |
    | 12 | UNIT-PRICE | Unit price differs from LC-stated price | UCP 30, ISBP C | Det |
    | 13 | PARTIAL-SHIP | Partial shipment when 43P = NOT ALLOWED | UCP 31 | Det |
    | 14 | TRANSHIP | Transhipment indicated when prohibited (respect Art. 20(c) exceptions) | UCP 20(c) | Det |
    | 15 | BL-PORT-LOADING | Port of loading ≠ 44E | UCP 20(a)(iii) | Det+fuzzy |
    | 16 | BL-PORT-DISCHARGE | Port of discharge ≠ 44F | UCP 20(a)(iii) | Det+fuzzy |
    | 17 | BL-ON-BOARD | No on-board notation/date where required | UCP 20(a)(ii) | Det |
    | 18 | BL-CLEAN | Clauses declaring defective goods/packaging | UCP 27 | Semantic |
    | 19 | BL-FULL-SET | Originals presented < originals issued / 46A requirement | UCP 20(a)(iv), 17 | Det |
    | 20 | BL-CONSIGNEE | Consignee not as required (to order of X) | 46A, ISBP E | Det+fuzzy |
    | 21 | BL-NOTIFY | Notify party not as required | 46A, ISBP E | Det+fuzzy |
    | 22 | BL-FREIGHT | Freight prepaid/collect inconsistent with 46A/Incoterm | 46A, UCP 26(b) | Det |
    | 23 | BL-CARRIER-SIGN | Carrier not named / not signed by carrier, master or agent with capacity | UCP 20(a)(i) | Det+visual |
    | 24 | BL-CHARTER-PARTY | Indicates subject to charter party when not allowed | UCP 20(a)(vi), 22 | Det |
    | 25 | BL-ON-DECK | States goods loaded on deck | UCP 26(a) | Det |
    | 26 | BL-ENDORSEMENT | To-order B/L not endorsed | ISBP E | Visual/manual |
    | 27 | AWB-AIRPORTS | Airport of departure/destination ≠ LC | UCP 23(a)(iii) | Det |
    | 28 | AWB-FLIGHT-DATE | Actual flight date notation (when required) vs 44C | UCP 23(a)(ii) | Det |
    | 29 | INS-COVERAGE | Coverage < 110% CIF/CIP or LC % | UCP 28(f)(ii) | Det |
    | 30 | INS-CURRENCY | Insurance currency ≠ LC currency | UCP 28(f)(i) | Det |
    | 31 | INS-DATE | Insurance dated after shipment without earlier-effect wording | UCP 28(e) | Det |
    | 32 | INS-RISKS | Risks covered don't match 46A (ICC A, war, strikes) | UCP 28(g)(h) | Semantic |
    | 33 | INS-ISSUER | Issued by broker / cover note | UCP 28(a)(c) | Det |
    | 34 | INS-ROUTE | Covered from/to doesn't include the LC route | UCP 28(f)(iii) | Det+fuzzy |
    | 35 | INS-ORIGINALS | Not all originals presented | UCP 28(b) | Det |
    | 36 | COO-ORIGIN | Country of origin ≠ LC requirement | 46A, ISBP L | Det |
    | 37 | COO-ISSUER | Issuer ≠ required body (e.g. chamber of commerce) | 46A, ISBP L | Det+fuzzy |
    | 38 | COO-CONSIGNEE | Consignee conflicts with transport document | UCP 14(d), ISBP L | Det+fuzzy |
    | 39 | PL-QTY-CONFLICT | Packing list packages/weights conflict with B/L/invoice | UCP 14(d) | Det |
    | 40 | WEIGHT-CONFLICT | Gross/net weight conflicts across docs | UCP 14(d) | Det |
    | 41 | MARKS-CONFLICT | Shipping marks conflict across docs | UCP 14(d), ISBP A | Det+fuzzy |
    | 42 | LC-NUMBER-REF | LC number required on docs but missing/wrong | 47A | Det |
    | 43 | DOC-MISSING | Document required by 46A not presented | UCP 14(a), 46A | Det |
    | 44 | DOC-COPIES | Originals/copies count not met | UCP 17, 46A | Det |
    | 45 | DOC-DATED-AFTER-PRES | Document dated after presentation date | UCP 14(i) | Det |
    | 46 | DOC-SIGNED | Required signature missing | 46A, UCP 3 | Visual |
    | 47 | BEN-ADDRESS | Beneficiary/applicant address country conflicts | UCP 14(j) | Det |
    | 48 | INSPECT-CERT | Inspection cert issuer/date/content doesn't meet 46A | 46A, ISBP Q | Semantic |
    | 49 | NON-DOC-COND | Non-documentary condition in 47A (advisory: disregard) | UCP 14(h) | Info |
    | 50 | AMEND-UNACCEPTED | Docs comply only with an amendment not yet accepted | UCP 10 | Det |

  - Acceptance criteria: Catalogue signed off by domain expert. Each rule has ≥ 2 positive and ≥ 2 negative examples. References validated against licensed texts.
  - Estimate: 3 (domain expert) + review

- **Task 5.4: Date & period rules**
  - Description: Implement date rules (1–3, 28, 31, 45, 50) including UCP Art. 3 date expressions and banking-day logic.
  - Inputs / Outputs: LC dates, document dates, presentation date / findings.
  - Implementation notes: Date-term parser for 44D/47A wording ("on or about" = ±5 calendar days inclusive; "to/until/till/from/between" inclusive; "before/after" exclusive; "first half"/"second half"; "beginning/middle/end" = 1–10/11–20/21–last). Shipment date = on-board notation date if present, else issue date (Art. 19–25 per document type). Bank holiday calendar per place of presentation (`holidays` lib + tenant overrides) for Art. 29 extensions and Art. 14(b) five-banking-day examination clock.
  - Acceptance criteria: Hypothesis property tests on date math. 60-case table test incl. Art. 29 holidays and on-board vs issue date. Zero false positives on the golden set's compliant presentations for these rules.
  - Estimate: 3

- **Task 5.5: Amount, tolerance & quantity rules**
  - Description: Rules 4, 5, 11, 12, 13 with Art. 30 tolerances, partial drawings and available balance across prior drawings.
  - Inputs / Outputs: LC 32B/39A/45A, prior drawings, invoice/draft amounts and quantities / findings.
  - Implementation notes: `Decimal` everywhere. Art. 30(a) "about/approximately" applies ±10% to whatever it qualifies (amount, quantity or unit price). Art. 30(b) ±5% quantity only if not stated in packing units or individual items and the drawing amount ≤ LC. Art. 30(c) up to 5% less allowed when full quantity shipped and price not reduced. Track `lc_drawings` to compute available balance.
  - Acceptance criteria: 40 table tests incl. "about" on quantity only, units vs bulk, second drawing exceeding balance.
  - Estimate: 3

- **Task 5.6: Invoice-specific rules**
  - Description: Rules 6–8, 12, 42 plus invoice-internal arithmetic (qty × unit price = line total; sum = total; amount in words = figures).
  - Inputs / Outputs: invoice extraction / findings.
  - Implementation notes: Party matching via `party_match(a, b)` = normalised name rapidfuzz ≥ 90 **and** country match, with abbreviations table (LTD/LIMITED, CO/COMPANY, PVT). Misspellings that don't affect meaning aren't discrepancies per ISBP A23 (indicative), so such cases are `minor` with a note, not `major`. Arithmetic tolerance 0.01 per line.
  - Acceptance criteria: Unit tests for each rule. On golden set, invoice rule precision ≥ 90%, recall ≥ 90%.
  - Estimate: 3

- **Task 5.7: Transport-document rules**
  - Description: Rules 14–28 across B/L, sea waybill, charter party B/L, multimodal, AWB, road/rail, with type-specific UCP articles 19–25.
  - Inputs / Outputs: transport doc extraction + visual marks + LC / findings.
  - Implementation notes: Dispatch by transport doc type to the right article. Port matching uses LOCODE first, then the LC wording (an LC naming a geographical area such as "any Chinese port" means the doc must show an actual port within it). Transhipment: implement Art. 20(c)(ii) container/trailer/LASH exception. "Clean" check feeds semantic rule 18 with clause text.
  - Acceptance criteria: 80 table tests. Golden-set precision ≥ 90%, recall ≥ 90% for these rules.
  - Estimate: 4

- **Task 5.8: Insurance-document rules**
  - Description: Rules 29–35.
  - Inputs / Outputs: insurance extraction + invoice + LC / findings.
  - Implementation notes: Coverage basis: when CIF/CIP value can't be determined, 110% of the greater of the amount honoured/negotiated or the invoice gross value (Art. 28(f)(ii)). Effective-date wording detection ("cover effective from the date of loading") via regex + LLM fallback.
  - Acceptance criteria: 25 table tests incl. no-CIF-value fallback and earlier-effective clause.
  - Estimate: 2

- **Task 5.9: Cross-document consistency engine**
  - Description: Generic "data must not conflict" checks (Art. 14(d)) across all documents for a configurable list of shared data points.
  - Inputs / Outputs: all extractions / conflict findings with evidence on each side.
  - Implementation notes: Data-point registry: `lc_number, invoice_number refs, shipper/consignor, consignee, notify, vessel/voyage, ports, B/L number, container/seal numbers, marks, packages count, gross/net weight, goods description (semantic), country of origin, dates`. Each data point has a comparator (exact, numeric with tolerance, fuzzy, LOCODE, semantic). Art. 14(d) says "need not be identical, but must not conflict", so comparators return `identical | equivalent | conflict | unknown`, and only `conflict` produces a finding.
  - Acceptance criteria: Matrix view data available for UI (data point × document). Seeded conflicts in 30 test sets found with ≥ 95% recall and ≤ 5% false conflicts.
  - Estimate: 3

- **Task 5.10: RAG knowledge base ingestion**
  - Description: Ingest UCP 600, ISBP 821, URC 522, eUCP, ICC opinion summaries and bank guidelines into a searchable store, chunked by article/paragraph, with licence metadata.
  - Inputs / Outputs: licensed source documents / `kb_documents`, `kb_chunks(embedding vector(1024), article_ref, source, licence, tenant_id NULL|uuid)`.
  - Implementation notes: Chunk by structure (one article/paragraph per chunk, with heading path), not by token count. Hybrid retrieval: Postgres full-text (BM25-like `ts_rank`) + pgvector HNSW, fused with RRF, plus **direct lookup by article reference** (rules know their refs, so retrieval for semantic checks is mostly deterministic). **Licensing:** store ICC full text only under a licence that permits it (ICC sells digital licences). Otherwise store your own paraphrased summaries and cite by reference. Bank-specific guidelines scoped by `tenant_id`.
  - Acceptance criteria: Lookup by ref (e.g. `UCP600 18(c)`) returns the exact chunk. Retrieval recall@5 ≥ 90% on 100 examiner questions. Licence field mandatory, and unlicensed sources are blocked from tenant display.
  - Estimate: 3

- **Task 5.11: LLM semantic checks**
  - Description: Implement semantic rules (9, 10, 18, 32, 48 and the semantic comparator in 5.9) as LLM calls with retrieved rule text, strict JSON output, and evidence quotes. The output is a *suggested finding*, never a decision.
  - Inputs / Outputs: LC text spans + document field values with line IDs + retrieved rule chunks / `{verdict: compliant|discrepant|uncertain, reasoning, quotes[], refs[], confidence}`.
  - Implementation notes: Prompt (c) in file 04. Validate that quoted text exists in inputs (substring/fuzzy ≥ 95) and refs exist in the KB; otherwise downgrade to `uncertain`. Pre-filters to avoid LLM calls: exact/normalised string match means compliant without a call. Self-consistency for `discrepant` verdicts on critical rules (2 runs; disagreement → uncertain). Cache by hash of (inputs, prompt version, model).
  - Acceptance criteria: On 150 annotated goods-description pairs: precision ≥ 85%, recall ≥ 90% for discrepant. 100% of outputs have verified quotes. ≥ 40% of comparisons resolved by pre-filter without an LLM call.
  - Estimate: 4

- **Task 5.12: Discrepancy report assembly**
  - Description: Merge, deduplicate and rank findings into a report, with a printable PDF and JSON.
  - Inputs / Outputs: findings / `report.json`, `report.pdf` (WeasyPrint).
  - Implementation notes: Dedupe by (rule family, evidence overlap), e.g. ports conflict flagged by both 15 and 5.9 shows once with both refs. Sort by severity, then document order. Sections: summary (compliant / discrepant / needs review), discrepancies with citations, not-evaluable checks, screening hits (UC6), LC conditions checked list. Watermark if conditions are unconfirmed or fields unverified.
  - Acceptance criteria: Report renders for 20 golden sets. No duplicate findings for the same root cause. Every item shows ref + document + page.
  - Estimate: 2

- **Task 5.13: Bank-specific configurable rules** *(decision tables in MVP; editor UI Phase 2)*
  - Description: Let each bank tune severity, enable/disable rules, set tolerances and add its own simple rules and guideline text without code changes.
  - Inputs / Outputs: tenant config / effective rule set per tenant + version.
  - Implementation notes: Zen engine JSON decision tables (e.g. `severity_overrides`, `party_match_threshold`, `holiday_calendar`, `require_lc_number_on_docs`). Rule-set versions are immutable and referenced by each check run (for audit and reproducibility). Phase 2: JDM editor UI embedded, with maker-checker approval.
  - Acceptance criteria: Changing a severity in a table changes the next run's output, and old runs still reproduce with their pinned rule-set version.
  - Estimate: 3

- **Task 5.14: Rule test harness & coverage**
  - Description: Fixture-based test harness for rules plus a golden "presentation" regression suite.
  - Inputs / Outputs: YAML fixtures (LC + doc extractions + expected findings) / pytest results, per-rule coverage report.
  - Implementation notes: `tests/rules/fixtures/{rule_id}/*.yaml`. Golden presentations from UC12 run nightly with precision/recall per rule.
  - Acceptance criteria: Every rule has ≥ 4 fixtures. Nightly report shows per-rule P/R with trend.
  - Estimate: 2

---
### Usecase 6: Compliance & sanctions screening
**Goal:** Screen every party, vessel, port, country and goods line against sanctions and dual-use lists, flag trade-based money-laundering red flags, and manage alerts with an auditable disposition workflow.
**Tech used:** OpenSanctions (data licence for commercial use), OFAC SDN/Consolidated, UN, EU FSF, UK OFSI/HMT, India MHA/UAPA lists, rapidfuzz, `jellyfish` (phonetic), `unidecode`, ICU transliteration, Lloyd's List Intelligence / alternative maritime API, EU Annex I dual-use list, Wassenaar, India SCOMET list, Postgres trigram (`pg_trgm`)
**Depends on:** UC3, UC4

- **Task 6.1: Sanctions list ingestion**
  - Description: Daily (and on-demand) ingestion of sanctions lists into a normalised entity store with versioning and delta tracking.
  - Inputs / Outputs: list feeds (XML/CSV/FtM JSON) / `sanction_entities`, `sanction_names` (aliases, transliterations), `sanction_list_versions`.
  - Implementation notes: Use OpenSanctions' consolidated FollowTheMoney export as the primary feed (check commercial licensing), plus direct OFAC/UN/EU/UK feeds for authority. Precompute normalised name tokens, phonetic keys (Double Metaphone), and `pg_trgm` index. Keep each list version so any past screening can be reproduced.
  - Acceptance criteria: Full refresh < 15 min. Delta detection reports added/removed entities. Any screening result references the list version used.
  - Estimate: 3

- **Task 6.2: Screening subject extraction**
  - Description: Build the screening subject set from LC + documents: parties (applicant, beneficiary, banks, shipper, consignee, notify, carrier, agent, insurer, inspection company), vessels (name + IMO), ports, countries, goods lines.
  - Inputs / Outputs: LC + extractions / `screening_subjects[]` with source evidence.
  - Implementation notes: Dedupe the same party across docs (fuzzy). Split name/address. Extract IMO numbers via regex `IMO\s?\d{7}` with checksum validation. Countries from addresses, ports, origin.
  - Acceptance criteria: On golden set, ≥ 98% of parties and 100% of vessels/ports captured as subjects.
  - Estimate: 2

- **Task 6.3: Fuzzy name-matching engine**
  - Description: High-recall matching of names against sanctions names, tunable per tenant risk appetite, with explainable scores.
  - Inputs / Outputs: subject name + type + country / candidate hits with score breakdown.
  - Implementation notes: Pipeline: normalise (unidecode, casefold, strip legal forms and honorifics, token reorder) → candidate retrieval (`pg_trgm` similarity > 0.3 OR phonetic key match OR token blocking) → scoring: weighted `rapidfuzz` (token_set, partial, JaroWinkler) + phonetic + DOB/country/IMO secondary factors. Threshold default 0.85 (tenant-configurable). Good-guy/whitelist per tenant with expiry and approver.
  - Acceptance criteria: On a 2,000-pair test set (incl. transliterations, word reorder, typos), recall ≥ 98% at threshold, with false-positive rate measured and reported. p95 < 300 ms per subject.
  - Estimate: 4

- **Task 6.4: Vessel & port screening**
  - Description: Screen vessels (IMO, name, flag, owner/manager, sanctions status, AIS gaps if the provider offers it) and ports/transhipment points against sanctioned or high-risk locations.
  - Inputs / Outputs: vessel/port subjects / hits + risk indicators.
  - Implementation notes: Maritime API adapter (interface; Lloyd's List Intelligence or alternatives), results cached 24 h. Check vessel against sanctions lists by IMO (exact) and name. Flag-of-convenience and flag-hopping indicators. Port list: sanctioned/embargoed countries' ports, high-risk transhipment hubs (configurable).
  - Acceptance criteria: Sanctioned IMO in seeded data always hits. Provider outage marks screening `incomplete` (never a silent pass).
  - Estimate: 3

- **Task 6.5: Country / embargo screening**
  - Description: Flag countries under comprehensive or sectoral sanctions, and tenant-specific restricted countries, across all locations in the transaction.
  - Inputs / Outputs: country codes / hits with programme name.
  - Implementation notes: Table `country_programmes(country, programme, type: comprehensive|sectoral|high_risk, source, effective_from)`, maintained by compliance users, versioned.
  - Acceptance criteria: Comprehensive-embargo country anywhere in the route raises a critical hit.
  - Estimate: 1

- **Task 6.6: Dual-use & controlled goods screening**
  - Description: Flag goods descriptions that may match dual-use or controlled items (EU Annex I, Wassenaar, SCOMET, US CCL keywords) and HS codes of concern.
  - Inputs / Outputs: goods descriptions + HS codes / possible matches with list entry + rationale.
  - Implementation notes: Two stages: keyword/HS-code lexicon match (fast, high recall), then LLM classification with retrieved list entries ("could this description fall under control entry X? cite the entry"). Output is advisory for compliance review.
  - Acceptance criteria: 100 seeded controlled-goods descriptions: recall ≥ 95%. False-positive rate on 500 benign descriptions ≤ 5%.
  - Estimate: 3

- **Task 6.7: TBML — price anomaly detection** *(Phase 2)*
  - Description: Flag over/under-invoicing by comparing unit prices against reference prices by HS code, unit and period.
  - Inputs / Outputs: invoice lines (HS, qty, unit, unit price, currency, date) / anomaly score + reference band.
  - Implementation notes: Reference data: UN Comtrade unit values (bulk download), plus the tenant's own historical prices once volume allows. Convert to USD/kg or USD/unit (FX from ECB/RBI reference rates). Flag outside P5–P95, or > 3 robust z-score (MAD). Explain with reference band.
  - Acceptance criteria: On seeded anomalies (±50% of median) recall ≥ 90%. Each alert shows reference source, band and sample size.
  - Estimate: 3

- **Task 6.8: TBML — routing & pattern red flags** *(Phase 2)*
  - Description: Detect unusual routing (transhipment via high-risk hubs, illogical routes), goods/route mismatch, duplicate B/L across banks (from 1.10), third-party payments, and mismatch between parties' business and goods.
  - Inputs / Outputs: transaction data / red-flag list aligned with FATF/Egmont TBML indicators.
  - Implementation notes: Rule-based indicators (configurable), each with a reference to the indicator source. Graph of counterparties for repeated patterns (Phase 3).
  - Acceptance criteria: ≥ 12 indicators implemented with tests. Each flag cites its indicator.
  - Estimate: 2

- **Task 6.9: Alert management workflow**
  - Description: Queue and case management for screening hits: review, true/false positive disposition, escalation, four-eyes closure, evidence.
  - Inputs / Outputs: hits / `screening_alerts` with status history.
  - Implementation notes: States: `new → in_review → escalated → closed_true_positive | closed_false_positive`. Mandatory disposition reason, four-eyes for closing true positives. Hits on a transaction block final approval until closed (configurable). SLA timers.
  - Acceptance criteria: A transaction with an open critical hit cannot be approved. Every disposition is audited with user, reason, list version and score.
  - Estimate: 3

---
### Usecase 7: Examiner review workbench
**Goal:** Give bank examiners a fast, keyboard-friendly workspace to verify extracted data, accept/reject/edit AI findings with full evidence, make the final decision, and generate feedback for AI improvement.
**Tech used:** Next.js (App Router), React, TypeScript, Tailwind, shadcn/ui, TanStack Query + Table, PDF.js (`pdfjs-dist`) with custom overlay layer, react-resizable-panels, Zustand, SSE
**Depends on:** UC3, UC4, UC5, UC6, UC10

- **Task 7.1: Work queue & transaction overview**
  - Description: Queue of presentations with filters (status, SLA due, assignee, applicant, amount, risk), and a transaction summary page.
  - Inputs / Outputs: API list endpoints / queue UI.
  - Implementation notes: Server-side pagination and sorting. SLA badge using the 5-banking-day clock (Art. 14(b)). Columns configurable and saved per user.
  - Acceptance criteria: Loads 10k transactions with filter response < 500 ms (API p95). SLA badge colours match due dates.
  - Estimate: 3

- **Task 7.2: Document viewer with field highlighting**
  - Description: PDF.js viewer with an overlay that highlights bboxes for fields and evidence, synchronised with field/finding panels, plus a side-by-side mode for comparing two docs.
  - Inputs / Outputs: original PDF + bboxes / interactive viewer.
  - Implementation notes: Render PDF.js canvas + an absolutely positioned SVG overlay, transforming normalised bboxes by viewport scale/rotation. Clicking a field scrolls to the page and pulses its bbox. Clicking a bbox selects the field. Lazy page rendering, thumbnails strip, zoom/rotate. Split view: LC (MT700 text with highlighted spans) | document.
  - Acceptance criteria: Highlight alignment within 2 px at 50–200% zoom. Opening a 30-page PDF renders first page < 1.5 s. Keyboard shortcuts (J/K next/prev finding, A accept, R reject, E edit).
  - Estimate: 4

- **Task 7.3: Extracted data panel & field verification**
  - Description: Per-document field list showing value, confidence, agreement status, and verify/edit controls. Edits trigger rule re-runs.
  - Inputs / Outputs: extracted fields / verified/edited fields (`field_edits` with old/new values).
  - Implementation notes: Low-confidence and disagreement fields first. Inline edit with normalisation preview ("12/03/25 → 2025-03-12?"). Optimistic UI, then re-check via API, then SSE update of findings.
  - Acceptance criteria: Editing a field updates dependent findings in < 5 s. Every edit is stored with user, timestamp, old/new value and reason (optional).
  - Estimate: 3

- **Task 7.4: Findings panel (accept / reject / edit)**
  - Description: List of discrepancies and suggestions with evidence chips, refs (hover shows rule text from KB), AI reasoning, and actions.
  - Inputs / Outputs: findings / examiner dispositions.
  - Implementation notes: Each finding shows: title, severity, message, LC field, document+page links, refs, kind badge (Rule / AI-suggested / Manual), confidence. Reject requires a reason code (`false_positive_extraction`, `false_positive_rule`, `acceptable_per_isbp`, `waived`, `other`). Edit allows changing text/severity. Bulk actions.
  - Acceptance criteria: Every AI-suggested finding requires an explicit human disposition before final decision. Reason codes captured 100%.
  - Estimate: 3

- **Task 7.5: Manual discrepancy creation**
  - Description: Examiner adds a discrepancy the system missed, drawing a box on the document and selecting a rule/reference.
  - Inputs / Outputs: user input / `discrepancies` (created_by=user) + missed-finding feedback.
  - Implementation notes: Drawing tool on overlay. Ref picker from the KB. These are recall-gap signals for UC12.
  - Acceptance criteria: Manual finding appears in report and MT734 draft. Logged as `missed_by_system`.
  - Estimate: 1

- **Task 7.6: Final decision workflow (maker-checker)**
  - Description: Examiner proposes a decision (compliant / discrepant / refuse) and a checker approves, with configurable four-eyes thresholds.
  - Inputs / Outputs: dispositions / `reviews` row, status `approved_compliant | approved_discrepant | refused`, outbound events (UC11), MT734/750 draft (P2).
  - Implementation notes: Preconditions: all AI findings dispositioned, all needs-review fields verified, no open critical screening alerts, LC conditions confirmed. Four-eyes required above an amount threshold or for any discrepant decision (tenant config). Maker ≠ checker enforced server-side. Snapshot all inputs (hash) at decision time.
  - Acceptance criteria: Server rejects approval by the same user as maker. Decision is blocked while preconditions fail, with a list of blockers. Snapshot hash stored in audit log.
  - Estimate: 3

- **Task 7.7: Feedback capture for AI improvement**
  - Description: Turn every edit, rejection, manual finding and classification override into structured feedback records for evaluation and prompt improvement.
  - Inputs / Outputs: user actions / `ai_feedback` (type, target, before, after, reason, model/prompt version).
  - Implementation notes: Link feedback to `llm_call_id` and `prompt_version`. Weekly export to the eval pipeline (UC12.7). Opt-in per tenant for use beyond their own tenant (contractual).
  - Acceptance criteria: 100% of corrections produce feedback rows linked to the originating AI output. Tenant opt-out respected (verified by test).
  - Estimate: 2

- **Task 7.8: Assignment, SLA & notifications**
  - Description: Assign/reassign work, team queues, SLA alerts for the examination deadline.
  - Inputs / Outputs: transactions / assignments + alerts.
  - Implementation notes: Round-robin or skill-based (doc type/currency) assignment. Celery beat SLA checker. In-app + email notifications.
  - Acceptance criteria: Transactions approaching day 4 of 5 banking days alert the team lead. Reassignment audited.
  - Estimate: 2

---
### Usecase 8: Client portal for corporates
**Goal:** Let exporters/importers onboard, pre-check documents against their LC before presenting, submit to their bank, and resolve discrepancies collaboratively, with an AI assistant that explains findings.
**Tech used:** Next.js, shadcn/ui, Keycloak Organizations, FastAPI, SSE/WebSockets, SendGrid/SES, Web Push (optional), LLMGateway + RAG
**Depends on:** UC1–UC5, UC7, UC10

- **Task 8.1: Corporate onboarding & user management**
  - Description: Self-signup or bank-invited onboarding for corporate organisations, with company KYC-lite details, users and roles, and bank relationship linking.
  - Inputs / Outputs: invite link or signup form / `organizations`, `users`, `org_bank_links`.
  - Implementation notes: Keycloak org + invite flow, email verification, MFA (TOTP/WebAuthn) mandatory. Roles: `corp_admin`, `corp_preparer`, `corp_viewer`. Bank approves the link before any submission. Terms acceptance recorded.
  - Acceptance criteria: Invited user onboards in < 3 min. Cannot submit to a bank until the link is approved. MFA enforced.
  - Estimate: 3

- **Task 8.2: Transaction creation & upload UX**
  - Description: Create an LC (upload MT700/LC PDF or select an LC advised via the bank) and upload document sets with drag-and-drop, progress and auto-classification preview.
  - Inputs / Outputs: files / transaction in `draft`.
  - Implementation notes: Reuse UC1 API. Show classification + segmentation results with override. Checklist of 46A-required documents and which are present.
  - Acceptance criteria: User sees 46A checklist with presence indicators within 2 min of upload for a 10-document set.
  - Estimate: 3

- **Task 8.3: Pre-check results view**
  - Description: Corporate-friendly view of findings with plain-language explanations, evidence highlights and "how to fix" guidance.
  - Inputs / Outputs: findings / UI + downloadable pre-check report.
  - Implementation notes: Same engine as bank, with tenant-of-bank rule set if linked (so pre-check uses the bank's tolerances). Explanations generated once per finding type and cached. Disclaimer: "pre-check is advisory; the bank's examination is final".
  - Acceptance criteria: Every finding shows a fix suggestion and a document highlight. Report PDF downloadable.
  - Estimate: 3

- **Task 8.4: Submit presentation to bank**
  - Description: Submit a pre-checked set to the linked bank, creating a bank-side transaction with the documents and pre-check results visible to the examiner.
  - Inputs / Outputs: draft / `submitted` transaction in the bank tenant (cross-tenant handoff) + receipt.
  - Implementation notes: Explicit data-sharing record (corp → bank). Bank tenant gets a copy (not a shared row) to keep isolation clean. Presentation timestamp recorded (it matters for the 21-day and expiry checks). Optional e-signature of the covering schedule.
  - Acceptance criteria: Bank examiner sees the transaction within 10 s of submission. Presentation date stored, immutable and audited.
  - Estimate: 2

- **Task 8.5: Discrepancy collaboration threads**
  - Description: Comment threads per discrepancy between bank and corporate, with mentions, attachments, and status (open, corporate responded, resolved).
  - Inputs / Outputs: comments / `comments` rows, notifications.
  - Implementation notes: Internal-only (bank) vs shared comments flag, enforced server-side. Attachments go through the UC1 scan pipeline.
  - Acceptance criteria: Bank internal notes never visible to corporate (authorisation test). Notifications on new comments within 1 min.
  - Estimate: 3

- **Task 8.6: Corrections & resubmission (versioning)**
  - Description: Corporate replaces/adds corrected documents; system re-checks and shows a diff of findings between versions.
  - Inputs / Outputs: corrected docs / new `presentation_version`, finding diff.
  - Implementation notes: Documents are immutable. Corrections create new versions, and the old versions are kept for audit. Re-check reuses unchanged extractions.
  - Acceptance criteria: Replacing one document re-processes only that document. Version history shows who changed what.
  - Estimate: 2

- **Task 8.7: Status tracking & notifications**
  - Description: Timeline of each transaction (uploaded, pre-checked, submitted, under examination, discrepancies raised, resolved, accepted/refused) with email/in-app notifications and preferences.
  - Inputs / Outputs: domain events / notifications.
  - Implementation notes: Event-driven from the outbox. Templates in MJML. Per-user preferences. Digest option.
  - Acceptance criteria: Each status change produces a timeline entry and notification per preference. Unsubscribe works.
  - Estimate: 3

- **Task 8.8: AI assistant to explain findings** *(Phase 2)*
  - Description: Chat panel scoped to the current transaction that explains discrepancies, cites rules, and suggests fixes. No authority to change data or decisions.
  - Inputs / Outputs: question + transaction context + KB / answer with citations.
  - Implementation notes: RAG over KB (licence-filtered) + transaction findings (only the user's tenant data). System prompt forbids legal guarantees and stays within scope. Refuses out-of-scope topics. Every answer cites a ref or a finding ID. Rate-limited, logged, with thumbs up/down feedback.
  - Acceptance criteria: On 50 test questions, ≥ 90% answers rated correct by the domain expert with valid citations. Zero cross-tenant data leakage (red-team test set of 30 prompt-injection attempts).
  - Estimate: 4

---
### Usecase 9: Trade analytics & reporting
**Goal:** Turn operational events into trusted metrics (discrepancy trends, TAT, productivity, counterparty risk, sanctions hits) with dashboards, exports and guarded natural-language querying.
**Tech used:** Transactional outbox, Postgres read replica (MVP) → ClickHouse + Debezium (P2), dbt-core (dbt-postgres → dbt-clickhouse), FastAPI, Recharts, Metabase (internal), sqlglot, LLMGateway
**Depends on:** UC5–UC8, UC10

- **Task 9.1: Event model & outbox**
  - Description: Define domain events and publish them reliably from the transactional DB.
  - Inputs / Outputs: state changes / `outbox_events` → consumers (analytics, webhooks, notifications).
  - Implementation notes: Events: `TransactionCreated, DocumentProcessed, ExtractionCompleted, CheckCompleted, FindingDispositioned, ScreeningAlertRaised/Closed, DecisionMade, PresentationSubmitted, CommentAdded`. Envelope `{event_id, type, version, tenant_id, occurred_at, actor, payload}`. JSON Schema per event type, registry in repo.
  - Acceptance criteria: Every state transition in the pipeline emits exactly one event (integration test). Schemas validated in CI.
  - Estimate: 2

- **Task 9.2: Analytics store & loading**
  - Description: MVP: an `analytics` schema on a read replica, populated from events and OLTP tables. Phase 2: ClickHouse fed by Debezium CDC.
  - Inputs / Outputs: events / raw tables `raw_events`, `raw_findings`, …
  - Implementation notes: Tenant ID on every row. Analytics API always filters by tenant from the token (never trusts the client). PII-minimised (no document text in analytics).
  - Acceptance criteria: Event-to-dashboard latency < 5 min. Tenant filter enforced in a shared query layer, and a test proves cross-tenant query is impossible.
  - Estimate: 3

- **Task 9.3: dbt models**
  - Description: Staging, intermediate and mart models for KPIs, with tests and docs.
  - Inputs / Outputs: raw tables / marts `fct_presentations`, `fct_findings`, `fct_reviews`, `fct_screening_alerts`, `dim_counterparty`, `dim_doc_type`, `dim_rule`, `dim_examiner`, `dim_date`.
  - Implementation notes: KPIs: discrepancy rate (by rule, doc type, beneficiary, applicant, country, port), first-time-right %, TAT (received → decision; split into machine time vs human time), examiner throughput and AI acceptance rate, AI precision proxy (accepted / suggested), screening hit rates and FP ratio, LLM cost per transaction. dbt tests: `unique`, `not_null`, `relationships`, `accepted_values` + custom tests for KPI bounds.
  - Acceptance criteria: `dbt build` green in CI against fixture data. Every mart column documented. KPI definitions signed off by product + domain expert.
  - Estimate: 4

- **Task 9.4: KPI & reporting APIs**
  - Description: Typed endpoints serving aggregated KPIs with filters, used by dashboards and exports.
  - Inputs / Outputs: filter params / JSON series.
  - Implementation notes: `GET /v1/analytics/kpis?metric=discrepancy_rate&group_by=rule&from=&to=`. Whitelisted metrics and dimensions. Cached 5 min.
  - Acceptance criteria: p95 < 800 ms on 1M findings (MVP Postgres). Role-scoped: corporates see only their org.
  - Estimate: 2

- **Task 9.5: Dashboards**
  - Description: Embedded dashboards for bank ops (TAT, queue, productivity), bank risk/compliance (discrepancy and screening trends, counterparty risk) and corporates (their discrepancy history, first-time-right).
  - Inputs / Outputs: KPI APIs / Recharts dashboards with drill-down to transactions.
  - Implementation notes: Date range, currency, product filters. Drill-through to the transaction list. Follow the dataviz guidelines for consistent colours and accessibility.
  - Acceptance criteria: 3 dashboards (ops, risk, corporate) with ≥ 6 charts each. Drill-down works. Numbers reconcile with SQL spot checks (QA script).
  - Estimate: 4

- **Task 9.6: Exportable reports**
  - Description: Scheduled and on-demand CSV/XLSX/PDF reports (monthly discrepancy report, examiner productivity, screening alert log for compliance).
  - Inputs / Outputs: report definition + schedule / files delivered by email/download.
  - Implementation notes: `openpyxl`, WeasyPrint. Celery beat schedules. Export events audited (data exfiltration control).
  - Acceptance criteria: Monthly report generated and emailed on schedule. Every export logged with user and row count.
  - Estimate: 2

- **Task 9.7: Natural-language-to-SQL** *(Phase 2/3)*
  - Description: Ask questions like "top 5 discrepancy reasons for beneficiary X last quarter" and get a table/chart with the generated SQL shown.
  - Inputs / Outputs: question / SQL + result + chart suggestion.
  - Implementation notes: Model receives only the semantic layer (dbt marts' docs + column descriptions + example queries), not raw tables. Output: SQL in strict JSON with `tables_used`. Few-shot library of 40 verified Q→SQL pairs.
  - Acceptance criteria: ≥ 85% execution accuracy on a 60-question benchmark. SQL always displayed to the user.
  - Estimate: 4

- **Task 9.8: NL2SQL guardrails**
  - Description: Make sure generated SQL is read-only, tenant-scoped, cost-bounded and safe.
  - Inputs / Outputs: candidate SQL / validated, rewritten SQL or rejection.
  - Implementation notes: Parse with `sqlglot`. Allow only `SELECT`, only whitelisted mart tables/columns, inject `tenant_id = :tid` predicates via AST rewrite (not string concat), enforce `LIMIT 10000`, statement timeout 10 s, run as a read-only DB role with RLS. Reject multiple statements, comments, functions outside the allowlist.
  - Acceptance criteria: 50 adversarial prompts (DDL/DML, cross-tenant, `pg_sleep`, union to system tables) all blocked. RLS also blocks if the rewrite fails (defence in depth test).
  - Estimate: 2
