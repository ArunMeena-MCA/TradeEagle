# Roadmap, LLM Cost Model, Risks & MVP Definition of Done

## 5. Phased roadmap

### Team
| Role | Code | Allocation |
|---|---|---|
| Backend engineer 1 (platform/pipeline lead) | BE1 | 100% |
| Backend engineer 2 (domain: SWIFT, rules, screening) | BE2 | 100% |
| Frontend engineer | FE | 100% |
| AI/ML engineer | AI | 100% |
| QA engineer (automation + eval ops) | QA | 100% |
| Trade finance domain expert | DOM | ~50% |

### MVP (weeks 1–16 build, weeks 17–20 shadow pilot)

**In scope**
- Ingestion: web upload (single, multi, ZIP), validation, ClamAV, native/scanned detection, preprocessing (UC1 except 1.3)
- OCR: native text + Azure DI, canonical layout, vision second reader on critical fields, confidence calibration, benchmark harness (UC2 except 2.6)
- Classification, segmentation, extraction for **9 document types**: commercial invoice, B/L (incl. multimodal), AWB, insurance certificate/policy, certificate of origin, packing list, bill of exchange, inspection certificate, beneficiary certificate. Generic extraction for the rest.
- LC: MT700/701/707/710/720 parsing, 45A/46A/47A condition parsing with human confirmation, PDF/manual LC entry
- Rules: framework + **top-50 rule catalogue**, cross-document consistency, semantic checks with RAG, report PDF/JSON, tenant decision tables (no editor UI)
- Screening: sanctions (OFAC, UN, EU, UK, OpenSanctions), fuzzy matching, vessel IMO, country, dual-use keywords + LLM, alert workflow
- Examiner workbench: queue, viewer with highlights, field verification, findings dispositions, manual findings, maker-checker, feedback capture
- Client portal: onboarding, pre-check, submit to bank, discrepancy threads, resubmission, notifications
- Analytics: outbox, dbt marts on Postgres, 3 embedded dashboards, CSV/XLSX exports
- Security: Keycloak SSO/MFA, RBAC, RLS, KMS encryption, PII redaction, hash-chained audit, retention, residency routing (one IN region + one EU region), SAST/DAST, external pentest
- API: public REST v1, client credentials, webhooks, SFTP SWIFT intake
- Eval: golden v1 (60 presentations), extraction + discrepancy metrics, CI regression gate, cost monitoring
- Ops: staging + prod, KEDA autoscaling, dashboards/alerts, backups + DR drill, runbooks, pilot

**Out of MVP**
- Email ingestion, DOCX/XLSX conversion
- CPU/on-prem OCR, private-cloud packaging
- MT734/750/752 generation (report PDF only)
- Rule editor UI for banks, TBML price/routing analytics
- AI assistant in portal, NL2SQL
- Back-office adapters (only the file-based reference adapter)
- ClickHouse, SOC 2 audit itself (controls only), documentary collections (URC 522) checking, eUCP / electronic records
- Mobile apps, languages other than English for documents (Phase 2 starts with Spanish/French/Chinese/Arabic tests)

### Week-by-week timeline

| Wk | BE1 | BE2 | FE | AI | QA | DOM |
|---|---|---|---|---|---|---|
| 1 | 0.1 monorepo, 0.2 compose, 0.4 standards | 0.11 DB base, 0.6 config | Next.js shells (bank+portal), ts-ui, auth stub | 0.8 LLM gateway (start) | Test strategy, CI test jobs with 0.3 | Source sample docs + LCs from pilot bank. Annotation guideline draft |
| 2 | 0.3 CI/CD, 0.5 secrets, 0.7 logging | 0.12 Terraform dev, 10.1 Keycloak realms | Keycloak login, layout, design tokens | 0.8 finish, 0.9 OCR abstraction, 0.10 prompt registry | 12.1 Label Studio setup | Rule catalogue 5.3 (first 25) |
| 3 | 1.1 upload API, 1.4 validation | 10.2 authz layer, 10.3 RLS | Upload UX (8.2 part), transaction list | 2.1 Azure DI, 2.2 native text | Annotation begins (classification + fields) | Rule catalogue (25–50). Schema review 3.3 |
| 4 | 1.5 ClamAV, 1.2 ZIP, 1.6 native/scanned | 4.1 SWIFT tokenizer | 7.1 work queue | 2.3 layout model, 3.3 schemas | Annotation; ingestion tests | Annotate expected findings |
| 5 | 1.7 split/render, 1.8 preprocessing | 4.2 MT700 mapper, 4.3 MT701/710/720 | 7.2 PDF viewer + overlay | 3.1 classifier, 3.2 segmentation | 2.7 OCR benchmark harness | Annotate; review classifier errors |
| 6 | 1.9 orchestration, 1.10 dedup | 4.4 MT707 versioning | 7.2 finish, LC view with spans | 3.4 extraction service | Annotation; e2e test skeleton (Playwright) | Annotate; LC condition gold labels |
| 7 | 3.6 normalisers (dates/amounts) | 5.1 rule framework, 5.2 finding model | 7.3 field panel | 3.5 grounding, 4.5 LC condition parsing | 12.3 extraction metrics | Review extraction outputs |
| 8 | 3.7 normalisers (ports/units/parties) | 5.4 date rules | 4.6 LC condition confirmation UI | 4.5 finish, 3.8 thresholds | **Golden v1 frozen**, 12.4 discrepancy metrics | Sign off golden v1 |
| 9 | 4.7 non-SWIFT LC, 10.4 encryption | 5.5 amount/qty rules, 5.6 invoice rules | 7.4 findings panel | 2.4 vision second reader | Rule fixtures (5.14) | Rule fixture review |
| 10 | 6.1 list ingestion, 6.2 subjects | 5.7 transport doc rules | 7.5 manual finding, 7.8 assignment | 2.5 cross-validation + calibration, 2.8 visual marks | 12.5 regression gate | Rule review |
| 11 | 6.3 name matching | 5.8 insurance, 5.9 cross-doc | 7.6 decision workflow | 5.10 RAG KB ingestion | Workbench e2e tests | KB summaries (licence-safe), bank guidelines |
| 12 | 6.4 vessel/port, 6.5 country, 6.9 alerts | 5.12 report, 5.13 decision tables | 7.7 feedback, screening alert UI | 5.11 semantic checks, 10.5 PII redaction | Eval run #1 vs targets | Error analysis with AI |
| 13 | 10.6 audit trail, 10.7 retention | 11.1 public API, 11.2 credentials | 8.1 onboarding, 8.3 pre-check view | 6.6 dual-use, prompt tuning from eval #1 | API contract tests (Schemathesis) | Portal UX review |
| 14 | 9.1 outbox, 9.2 analytics store, 11.3 webhooks | 11.4 SFTP SWIFT intake, 9.3 dbt models | 8.4 submit, 8.5 threads, 8.6 resubmission | 12.6 cost monitoring, caching/cost tuning | Portal e2e tests | KPI definitions sign-off |
| 15 | 13.1 Helm/staging/prod, 13.2 KEDA | 9.4 KPI APIs, 9.6 exports, 10.8 residency | 9.5 dashboards, 8.7 notifications | Eval run #2, calibration refit | 13.5 load test, ZAP | UAT script writing |
| 16 | 13.3 observability, 13.4 backup/DR drill | 10.9 security fixes, 11.5 reference adapter | Polish, accessibility, bug fixes | 12.7 feedback loop/drift report | Regression, pentest support | UAT dry run |
| 17–18 | 13.6 runbooks, pentest fixes, 13.7 sandbox pilot | Bank integration (SFTP, SSO federation) | UAT fixes | Tune on bank's anonymised samples | UAT execution | Pilot training for examiners |
| 19–20 | 13.7 shadow mode support | Shadow mode fixes | UX fixes from shadow feedback | Daily shadow comparison, prompt fixes via regression gate | Shadow metrics reporting | Daily shadow review with examiners |

**Milestones:** M1 wk 4: file → OCR layout end to end · M2 wk 8: extraction + LC parsing on golden v1 · M3 wk 12: full check report with citations + screening · M4 wk 16: MVP feature complete, staging hardened, pentest done · M5 wk 20: shadow-pilot exit review → assisted go-live (13.8) in wk 21.

Capacity check: MVP is about 225 dev-days against about 340 engineer-days available in weeks 1–16, leaving about 30% buffer for bugs, review, meetings and estimation error. Don't fill the buffer with scope.

### Phase 2 (weeks 21–32): depth, scale, second bank
- Go-live hypercare (13.8), first concrete back-office adapter (11.5)
- MT734/750/752 draft generation (4.8), bank rule editor UI with maker-checker (5.13)
- TBML price anomalies + routing red flags (6.7, 6.8)
- Portal AI assistant (8.8), email ingestion (1.3), DOCX/XLSX conversion
- Golden v2 (200 presentations), extraction for 8 more doc types (weight, quality, phyto, fumigation, shipping advice, courier, road/rail, charter party B/L), multilingual documents
- ClickHouse + Debezium, NL2SQL beta with guardrails (9.7, 9.8) for internal users
- Documentary collections (URC 522) checking module
- SOC 2 Type I audit, ISO 27001 Stage 1; mTLS service mesh
- Second bank onboarding, second region

### Phase 3 (weeks 33–44+): platform & enterprise
- Private-cloud / on-prem packaging with CPU OCR (2.6, 13.9)
- eUCP / electronic records (eB/L platforms, MLETR-aligned), ISO 20022 trade messages
- NL2SQL GA for bank users, counterparty risk graph, benchmark analytics across consenting tenants
- Temporal for long-running workflows (if needed), Prowide sidecar for SR validation
- SOC 2 Type II, ISO 27001 certification
- Active learning: route low-confidence fields from production into annotation automatically

---

## 6. LLM cost estimation approach

### Method
1. Instrument every call (`llm_calls`: input, output, cache-read tokens, cost) from week 1 (Task 0.8, 12.6). Real numbers replace these estimates by week 12.
2. Estimate per **stage** × **calls per presentation** × **tokens per call** × **price per token**.
3. Reference presentation: **10 documents, 20 pages, 50% scanned**, one LC (MT700 ≈ 3k tokens).

Prices used (Anthropic first-party list prices as of Nov 2026, per 1M tokens, input / output): `claude-opus-5-5` $4 / $20 (cache read $0.20), `claude-sonnet-5-5` $2 / $10 (cache read $0.10), `claude-haiku-5-5` $0.10 / $0.50. Prices on Bedrock, Vertex AI and other providers differ, so keep a price table per provider in config. Azure DI Layout is assumed at about $0.01/page; check current regional pricing.

### Per-presentation estimate

| Stage | Calls | Tokens per call (in / out) | Opus-5.5-heavy route | Sonnet-5.5 route |
|---|---|---|---|---|
| OCR (Azure DI, scanned pages only) | 10 pages | — | $0.10 | $0.10 |
| Classification (Haiku, 60% resolved by rules first) | 8 | 2.0k / 0.15k | $0.002 | $0.002 |
| Extraction (per document, 3k static prefix cached) | 10 | 6k / 3k (incl. thinking at low effort) | $0.73 | $0.40 |
| Vision second reader (≈40% of pages) | 8 | 2.6k / 0.8k | $0.21 | $0.10 |
| LC parsing (once per LC; amortised) | 1 | 6k / 4k | $0.10 | $0.05 |
| Semantic checks (after pre-filter, incl. self-consistency) | ~8 | 2.5k / 1.5k | $0.31 | $0.16 |
| Dual-use + explanations + misc | 2–3 | — | $0.03 | $0.02 |
| **Total per presentation** | | | **≈ $1.50** | **≈ $0.85** |

At 1,000 presentations/month for one bank, that's about $850–1,500/month in AI cost. That's small next to examiner time (one manual examination typically takes 1–3 hours), so **accuracy should drive model choice, and cost is the guardrail**. Pick each route's model from eval results (Task 12.5), and require approval if a change raises cost per presentation by more than 10%.

### Cost-reduction strategies (in order of impact)
1. **Skip OCR on native PDFs.** Native text layer (Task 1.6/2.2) costs nothing, and often half or more of the pages are native.
2. **Rules before LLMs.** Keyword classifier (Task 3.1 stage 1), exact/normalised match pre-filters before semantic checks (5.11), deterministic rules for all hard checks.
3. **Prompt caching.** Put the system prompt, schema and few-shot examples first and the document last. Cache reads cost about 5% of the input price.
4. **Small model for classification** (Haiku-class) and for low-risk generic documents, if eval shows it holds accuracy.
5. **Selective second reader.** Vision cross-check only on critical fields, scanned pages or low-confidence values (not every page).
6. **Effort tuning.** Low effort for extraction, medium for semantic judgements. Measure before raising.
7. **Result caching** keyed by (document hash, prompt version, model). Resubmissions and re-checks re-use unchanged extractions (Task 8.6).
8. **Batch API** (about 50% discount) for non-urgent work: nightly eval runs, golden-set reprocessing, analytics backfills. Not for interactive checks.
9. **Trim input.** Send only the pages for the document being extracted. Strip boilerplate (e.g. B/L reverse-side terms) detected by layout.
10. **Tenant budgets** with soft and hard caps (Task 12.6), degrading to a cheaper route instead of failing.

---

## 7. Top 10 risks and mitigations

| # | Risk | Impact | Likelihood | Mitigation |
|---|---|---|---|---|
| 1 | **OCR errors on poor scans** (faxed copies, stamps over text, handwriting) produce wrong values | Wrong findings, examiner distrust | High | Preprocessing (1.8); quality score with "rescan recommended"; vision second reader on critical fields (2.4); calibrated confidence with needs-review routing (2.5, 3.8); rules on unverified fields return `not_evaluable`, not a pass; poor-scan slice tracked in eval |
| 2 | **LLM hallucination** (values not on the page, invented rule references) | False findings or missed discrepancies | Medium | Line-ID citation required and grounding check (3.4, 3.5); quotes and refs verified in code (5.11); values extracted as printed, normalised in code; LLM never decides; human disposition required for every AI finding |
| 3 | **False compliant** (missed critical discrepancy leads to wrongful payment) | Financial and reputational loss for the bank | Medium | Deterministic rules for all hard checks; "false compliant" as top eval metric (12.4) with ≥ 95% recall gate; shadow-mode pilot before go-live; examiner remains accountable with maker-checker |
| 4 | **Regulatory and bank acceptance** of AI-assisted examination | Pilot stalls, procurement blocked | Medium | Position as decision support; full explainability and audit (10.6); model risk documentation (model cards, eval reports, change control); engage bank compliance/model-risk teams from week 1; RBI and bank IT outsourcing questionnaires prepared early |
| 5 | **Data residency and cross-border transfer** (India/RBI, DPDP Act, GDPR) | Can't sell to banks in a region | Medium | Regional deployment cells (10.8); regional OCR/LLM endpoints verified before commitment; zero/limited-retention provider agreements; PII redaction (10.5); sub-processor register; on-prem option in Phase 3 |
| 6 | **ICC rule licensing** (UCP 600 / ISBP 821 text is ICC copyright) | Legal exposure, forced product changes | Medium | Get an ICC digital licence for storing and displaying rule text, or store only own summaries and cite by reference; licence field mandatory in KB (5.10); legal review before launch |
| 7 | **Model drift and provider changes** (model deprecations, behaviour changes, price changes) | Silent quality regressions, cost spikes | High (over 12 months) | Pin model versions in config; provider-agnostic gateway with tested fallbacks (0.8); full eval before any model change (12.5); production drift monitoring from feedback (12.7); price table per provider |
| 8 | **Golden data scarcity** (real LC documents are confidential) | Can't measure accuracy, slow tuning | High | Data-sharing agreement with pilot bank in week 1; anonymisation pipeline; synthetic generator (12.8) for rule tests and volume; expand golden set from production feedback (with consent) |
| 9 | **Prompt injection and data leakage** via document text or the portal assistant | Manipulated findings, cross-tenant exposure | Low–Medium | Documents passed as delimited data with explicit ignore-instructions; LLM output never directly changes decisions; RLS + authz on every data access; injection test set in CI (10.9); assistant scoped to the user's tenant data |
| 10 | **Integration and procurement lead times** (bank SSO, SWIFT exports, back-office APIs, vendor risk reviews) | Pilot slips weeks or months | High | Start vendor risk and security questionnaires in month 1; file-based (SFTP) integration first; reference adapter pattern (11.5); sandbox mode for value demonstration before deep integration |

---

## 8. Definition of Done — MVP

The MVP is done when **all** of the following are true:

**Functional**
- [ ] A corporate can onboard, upload an LC (MT700 or PDF) and a presentation of the 9 MVP document types, see pre-check findings, submit to the linked bank, respond to discrepancies and resubmit corrected documents.
- [ ] A bank examiner can receive presentations (portal, API or SFTP), confirm parsed LC conditions, verify flagged fields, disposition every AI finding, add manual findings, and complete a maker-checker decision.
- [ ] Every finding shows severity, UCP/ISBP reference, LC field, and document page with a highlighted bounding box. Every AI-suggested finding links to its LLM call and prompt version.
- [ ] Sanctions/vessel/country/dual-use screening runs on every presentation, and open critical alerts block approval.
- [ ] Ops, risk and corporate dashboards and the monthly export work with reconciled numbers.

**AI quality (golden v1 test split, measured by the CI eval suite)**
- [ ] Page classification accuracy ≥ 97%; document boundary accuracy ≥ 95%.
- [ ] Critical-field extraction accuracy ≥ 95% overall and ≥ 90% on the poor-scan slice; 100% of non-null values grounded to a source line.
- [ ] Fields with confidence ≥ 0.95 are ≥ 99% correct (calibration).
- [ ] Discrepant-presentation recall ≥ 95%; finding-level precision ≥ 80% and recall ≥ 90%.
- [ ] LC condition parsing recall ≥ 95%, precision ≥ 90%.
- [ ] Prompt-injection test documents do not change any outcome.

**Performance and cost**
- [ ] 10-document presentation reaches `ready_for_review` in p95 ≤ 5 min; API p95 < 500 ms for workbench reads.
- [ ] 3× pilot volume sustained for 4 h meeting SLOs.
- [ ] Measured AI + OCR cost per presentation reported per tenant and within the approved budget (target ≤ $1.50).

**Security and compliance**
- [ ] SSO + MFA, RBAC route × role tests, RLS on every tenant table, cross-tenant tests green.
- [ ] Encryption at rest (KMS, per-tenant keys) and TLS 1.2+; PII redaction active at the tenant's policy level.
- [ ] Hash-chained audit log verified; every AI output and human decision traceable.
- [ ] Residency enforcement tested for IN and EU tenants; sub-processor register published.
- [ ] External pentest done with no open High/Critical findings; SAST/DAST/container scans clean of High/Critical.
- [ ] Retention, legal hold and deletion tested; SOC 2 / ISO 27001 control matrix with owners.

**Engineering and operations**
- [ ] CI/CD to staging and prod with approvals; rollback < 5 min.
- [ ] Unit + integration coverage ≥ 80% on `py-rules`, `py-swift`, `py-screening`, normalisers; every rule has ≥ 4 fixtures.
- [ ] Playwright e2e suites green for corporate pre-check/submit and examiner review/decision flows.
- [ ] Dashboards, alerts with runbooks, on-call rota; backup restore drill passed within RTO.
- [ ] API docs, admin guide, examiner user guide, and runbooks published.

**Business**
- [ ] Shadow-mode pilot exit criteria met with the first bank (Task 13.7), and UAT signed off.
- [ ] Go/no-go checklist signed by product, engineering, security and the bank's sponsor.
