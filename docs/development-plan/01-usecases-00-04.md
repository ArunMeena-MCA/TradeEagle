# Use Cases 0–4

---
### Usecase 0: Project setup & foundation
**Goal:** A monorepo, environments, CI/CD and cross-cutting libraries (config, logging, LLM/OCR abstraction, prompt registry) so feature work can start in week 2 without rework.
**Tech used:** uv, pnpm + Turborepo, Docker Compose, GitHub Actions, Terraform, Azure Key Vault / AWS Secrets Manager, External Secrets Operator, pydantic-settings, structlog, OpenTelemetry, LiteLLM, Langfuse, Alembic, pre-commit, ruff, mypy, ESLint, Prettier
**Depends on:** —

- **Task 0.1: Monorepo skeleton**
  - Description: Create the repository layout with Python and TS workspaces, shared packages and a root Makefile/justfile.
  - Inputs / Outputs: — / repo with the layout below; `just dev` boots the stack.
  - Implementation notes:
    ```
    apps/
      api/            FastAPI (public + internal APIs)
      worker/         Celery workers (ingest, ocr, extract, rules, screening)
      web-bank/       Next.js examiner workbench
      web-portal/     Next.js corporate portal
    packages/
      py-core/        config, logging, db, tenancy, audit, errors
      py-ai/          llm + ocr provider abstraction, prompt registry
      py-domain/      Pydantic domain models (LC, documents, discrepancies)
      py-rules/       rule framework + rule library
      py-swift/       MT parser
      py-screening/   sanctions/TBML
      ts-ui/          shared shadcn/ui components, PDF viewer
      ts-api-client/  generated from OpenAPI (openapi-typescript)
    prompts/          versioned prompt templates (YAML)
    schemas/          JSON Schemas per document type (generated from py-domain)
    infra/terraform/  infra/helm/  infra/compose/
    eval/             golden dataset manifests, eval runners
    docs/
    ```
  - Acceptance criteria: `uv sync && pnpm i` succeeds on a clean machine. `just test` runs an empty test suite green for every package. `CODEOWNERS` file present.
  - Estimate: 2

- **Task 0.2: Local environment (Docker Compose)**
  - Description: Compose stack for Postgres 16 + pgvector, Redis 7, MinIO (S3 API), Keycloak, ClamAV, Langfuse, Mailpit, and the api/worker/web apps with hot reload.
  - Inputs / Outputs: `.env.example` / running stack.
  - Implementation notes: Seed Keycloak realm via `--import-realm` JSON. Seed MinIO buckets via `mc` init container. Healthchecks on every service.
  - Acceptance criteria: `just up` gets every service healthy in < 3 min. `GET /healthz` returns 200 with DB/Redis/S3 checks.
  - Estimate: 2

- **Task 0.3: CI/CD pipelines**
  - Description: GitHub Actions for lint, typecheck, unit tests, build, image scan, SBOM and deploy to dev on merge to `main`.
  - Inputs / Outputs: PR / status checks, signed images in registry.
  - Implementation notes: Path-filtered jobs (Turborepo `--filter`, uv per-package). Services: Postgres + Redis containers for integration tests. Trivy image scan, Syft SBOM, cosign signing. OIDC federation to cloud (no long-lived keys). Environments `dev` (auto), `staging` (manual approval), `prod` (2 approvers).
  - Acceptance criteria: A PR touching only `apps/web-portal` skips Python jobs. A critical CVE fails the build. Merge to main deploys to dev in < 15 min.
  - Estimate: 3

- **Task 0.4: Coding standards & repo hygiene**
  - Description: Linters, formatters, commit conventions, PR template, ADR folder.
  - Inputs / Outputs: — / pre-commit config, `CONTRIBUTING.md`, `docs/adr/0001-*.md`.
  - Implementation notes: ruff (lint + format), mypy `--strict` on `packages/*`, ESLint + Prettier, Conventional Commits via commitlint, gitleaks pre-commit hook, PR template with a "touches AI output / audit?" checklist.
  - Acceptance criteria: pre-commit blocks a committed fake AWS key. mypy strict passes on packages.
  - Estimate: 1

- **Task 0.5: Secrets management**
  - Description: Store all secrets (DB, LLM keys, OCR keys, KMS refs) in a cloud vault and sync them to k8s. Local dev uses `.env`.
  - Inputs / Outputs: Vault entries / k8s Secrets mounted as env.
  - Implementation notes: External Secrets Operator → Azure Key Vault or AWS Secrets Manager. Per-tenant BYOK keys referenced by key ID only. Rotation runbook. No secrets in Helm values.
  - Acceptance criteria: Rotating the LLM API key in the vault reaches pods within 5 min without redeploy (reloader). gitleaks scan of full history is clean.
  - Estimate: 2

- **Task 0.6: Configuration system**
  - Description: Typed, layered config (defaults → env file → env vars → tenant overrides from DB).
  - Inputs / Outputs: env/DB / `Settings` object.
  - Implementation notes: `pydantic-settings` with nested models: `LLMSettings(routes: dict[str, ModelRoute])`, `OCRSettings`, `ResidencySettings`. Tenant overrides cached in Redis (TTL 60 s).
  - Acceptance criteria: App refuses to start on missing required settings, with a clear error. A tenant override of `llm.routes.extraction.model` takes effect without restart.
  - Estimate: 1

- **Task 0.7: Logging, tracing, error reporting**
  - Description: Structured JSON logs with correlation IDs, OpenTelemetry traces across API → Celery → providers, Sentry.
  - Inputs / Outputs: — / logs in Loki/ELK, traces in Tempo/Jaeger, errors in Sentry.
  - Implementation notes: structlog with `tenant_id`, `transaction_id`, `document_id`, `trace_id` context vars. OTel FastAPI + Celery + httpx instrumentation. **Log scrubber processor** that drops document text and PII fields. Sentry `before_send` scrubbing.
  - Acceptance criteria: One upload produces a single trace spanning API and all worker tasks. A grep for a seeded test IBAN in logs returns nothing.
  - Estimate: 2

- **Task 0.8: LLM provider abstraction layer**
  - Description: Provider-agnostic interface for chat, structured output, vision input and embeddings, with routing, retries, fallbacks, cost accounting and tracing.
  - Inputs / Outputs: `LLMRequest` (route name, prompt id+version, variables, schema, attachments) / `LLMResult` (parsed object, raw text, usage, cost, latency, provider, model, prompt version).
  - Implementation notes:
    ```python
    class LLMProvider(Protocol):
        async def complete_structured(self, req: StructuredRequest[T]) -> LLMResult[T]: ...
        async def embed(self, texts: list[str], model: str) -> list[list[float]]: ...

    class LLMGateway:   # what application code calls
        async def run(self, route: str, prompt_id: str, vars: dict, schema: type[T],
                      attachments: list[Attachment] = [], tenant: TenantCtx) -> LLMResult[T]:
            cfg = settings.llm.routes[route]            # model, fallbacks, max_tokens, effort
            req = self.prompts.render(prompt_id, vars)  # versioned template
            req = await self.redactor.apply(req, tenant)   # PII policy (UC10)
            for target in [cfg.primary, *cfg.fallbacks]:
                try: return await self._call(target, req, schema)  # Langfuse span, cost
                except (RateLimit, ProviderDown, SchemaInvalid): continue
    ```
    Adapters: `LiteLLMAdapter` (default) and `AnthropicAdapter` (native `anthropic` SDK for PDF input, citations, prompt caching, `inference_geo`). Validate every response against the Pydantic schema; on failure, one repair retry with the validation error, then fail. Persist every call to `llm_calls` (UC10 audit). Region pinning per tenant (EU/IN/US endpoints). Don't send `temperature`/`top_p` to current Claude models (the API rejects them); use `effort` and deterministic prompts instead.
  - Acceptance criteria: Switching `routes.extraction.primary` from provider A to B in config passes the same contract test suite. Schema-invalid output triggers exactly one repair retry. Each call records tokens, cost (USD), latency and prompt version.
  - Estimate: 4

- **Task 0.9: OCR provider abstraction**
  - Description: Interface returning a canonical layout model regardless of engine (Azure DI, vision LLM, Docling, PaddleOCR, PyMuPDF native).
  - Inputs / Outputs: page image or PDF bytes / `LayoutPage` (words, lines, tables, key-value pairs, each with bbox, confidence).
  - Implementation notes: Normalise bboxes to page-relative `[x0,y0,x1,y1]` in 0–1 floats plus page width/height in points, so the viewer and rules don't care which engine was used. See UC2 Task 2.3 for the model.
  - Acceptance criteria: Contract tests pass for the native-PDF and Azure DI adapters on 5 fixture pages.
  - Estimate: 2

- **Task 0.10: Prompt registry & versioning**
  - Description: Prompts stored as versioned YAML in `prompts/`, loaded at startup, synced to Langfuse for tracing and A/B.
  - Inputs / Outputs: `prompts/extract.commercial_invoice/v3.yaml` / rendered request + prompt hash.
  - Implementation notes: YAML fields `id, version, model_route, system, user_template (Jinja2, StrictUndefined), output_schema_ref, changelog`. Content hash stored with every LLM call. CI fails if a prompt changes without a version bump.
  - Acceptance criteria: Every `llm_calls` row links to an exact prompt version + hash. Changing prompt text without a bump fails CI.
  - Estimate: 2

- **Task 0.11: Database foundation**
  - Description: SQLAlchemy 2.0 async base, Alembic migrations, tenancy mixin, UUIDv7 IDs, timestamps, soft delete.
  - Inputs / Outputs: — / migration `0001_base` with `tenants`, `users`, `audit_log` (full schema in file 04).
  - Implementation notes: `TenantScoped` mixin adds `tenant_id NOT NULL` + an RLS policy created in the migration (UC10.3). Use `uuid7` for sortable IDs.
  - Acceptance criteria: `alembic upgrade head` / `downgrade base` round-trips in CI.
  - Estimate: 2

- **Task 0.12: Cloud baseline (Terraform)**
  - Description: Terraform modules for network, k8s cluster, Postgres (Flexible Server / RDS), Redis, object storage, KMS, registry, for `dev`.
  - Inputs / Outputs: tfvars / dev environment.
  - Implementation notes: Modules parameterised by region (e.g. `centralindia`, `westeurope`) for residency. Remote state with locking. Private endpoints for DB/storage. No public DB.
  - Acceptance criteria: `terraform apply` on an empty subscription creates dev in < 40 min. `tfsec`/`checkov` show no HIGH findings.
  - Estimate: 3

---
### Usecase 1: Document ingestion & preprocessing
**Goal:** Accept trade documents through every channel, make sure they're safe and valid, and turn them into clean per-page images and text layers ready for OCR and extraction.
**Tech used:** FastAPI, S3/Azure Blob presigned URLs, python-magic, PyMuPDF (fitz), pikepdf, OpenCV, Pillow, ClamAV (clamd), Celery, Microsoft Graph / IMAP, zipfile + defusedxml
**Depends on:** UC0

- **Task 1.1: Upload API (single and multi-file)**
  - Description: Create a transaction (presentation) and upload one or more files to it using presigned URLs. Register files after upload.
  - Inputs / Outputs: `POST /v1/transactions` → `POST /v1/transactions/{id}/files:initiate` (filename, size, sha256) → presigned PUT → `POST .../files/{fid}:complete` / `file` row with `status=uploaded`, Celery `ingest.file` enqueued.
  - Implementation notes: Max file 50 MB, max 200 files per transaction (configurable). Object key `tenant/{tid}/txn/{txid}/raw/{fid}`. Server verifies sha256 after upload. Idempotency-Key header.
  - Acceptance criteria: 20 files × 10 MB upload in parallel from the browser. Mismatched sha256 is rejected with 422. Duplicate `:complete` calls are idempotent.
  - Estimate: 3

- **Task 1.2: ZIP / bulk ingestion**
  - Description: Unpack ZIP archives server-side into individual files under the same transaction.
  - Inputs / Outputs: ZIP file / N child `file` rows with `parent_file_id`.
  - Implementation notes: Guard against zip bombs (max total uncompressed 500 MB, ratio > 100:1 rejected, max depth 1, max 500 entries), path traversal (normalise names) and encrypted zips (reject with reason). Skip `__MACOSX` and dotfiles.
  - Acceptance criteria: A 42.zip bomb is rejected in < 2 s. A ZIP with `../../etc/passwd` entries is safely flattened. A 100-file ZIP is fully registered.
  - Estimate: 2

- **Task 1.3: Email ingestion** *(Phase 2)*
  - Description: Per-tenant inbound mailbox (e.g. `docs+{tenant}@in.tradeeagle.io`). Attachments become a draft transaction matched by LC number in the subject/body.
  - Inputs / Outputs: email / draft transaction + files, sender verified.
  - Implementation notes: SES/SendGrid inbound parse webhook, or Microsoft Graph subscription for bank-hosted mailboxes. Check SPF/DKIM/DMARC results. Allowlist sender domains per tenant. Regex LC number extraction, falling back to manual assignment.
  - Acceptance criteria: An email from an allowlisted domain with 3 PDFs creates a draft in < 60 s. A non-allowlisted sender is quarantined and the tenant admin notified.
  - Estimate: 3

- **Task 1.4: File validation**
  - Description: Validate type by magic bytes, size, page count, encryption and corruption. Normalise images to PDF.
  - Inputs / Outputs: raw file / `validated` or `rejected(reason_code)`.
  - Implementation notes: Allowed: PDF, TIFF (multi-page), JPEG, PNG, HEIC (convert), DOCX/XLSX (convert via LibreOffice headless in an isolated container, Phase 2). Use `python-magic` (not extensions). `pikepdf` to detect encryption and repair broken xref. Reject PDFs with JavaScript/embedded files, or strip them (pikepdf). Max 100 pages per file.
  - Acceptance criteria: A renamed `.exe → .pdf` is rejected. A password-protected PDF is rejected with `PDF_ENCRYPTED`. A slightly corrupted PDF is repaired and processed. Reason codes appear in the UI.
  - Estimate: 2

- **Task 1.5: Virus / malware scanning**
  - Description: Scan every file (and ZIP child) before any further processing. Quarantine infected files.
  - Inputs / Outputs: object key / `scan_status` ∈ {clean, infected, error}.
  - Implementation notes: clamd over TCP (INSTREAM) as a sidecar, freshclam updates hourly. Infected objects move to a `quarantine/` prefix with a deny-all bucket policy. Optional cloud-native scan event as a second layer. Fail closed.
  - Acceptance criteria: The EICAR test file is quarantined and the transaction flagged. Scanner down means files stay `pending_scan` (no bypass). p95 scan < 3 s for 10 MB.
  - Estimate: 2

- **Task 1.6: Native vs scanned PDF detection**
  - Description: Decide per page whether a reliable text layer exists, or whether OCR is needed.
  - Inputs / Outputs: PDF page / `page.text_source` ∈ {native, scanned, hybrid}, `native_text_coverage` float.
  - Implementation notes: PyMuPDF: chars per page, ratio of text-bbox area to page area, ratio of image area to page area, check for invisible OCR text layers (render mode 3, which means a previous OCR whose quality is unknown, so treat it as `hybrid`). Garbage check: share of non-dictionary tokens > 30% means scanned. Thresholds tuned on 200 labelled pages.
  - Acceptance criteria: ≥ 98% accuracy on a 200-page labelled set. Native pages skip external OCR (saves cost; see the cost section).
  - Estimate: 2

- **Task 1.7: Page splitting & rendering**
  - Description: Split files into pages, render each to PNG at 300 DPI (OCR) and a 150 DPI WebP (viewer), store the text layer.
  - Inputs / Outputs: validated file / `page` rows + images in `.../pages/{n}.png|webp`.
  - Implementation notes: `fitz.Page.get_pixmap(dpi=300)`. Keep the original PDF for the viewer (PDF.js renders vector). Store page width/height in points for bbox mapping. Run in parallel with a Celery group per page.
  - Acceptance criteria: A 30-page file renders in < 20 s on a 2-vCPU worker. Page count matches the source.
  - Estimate: 2

- **Task 1.8: Image preprocessing**
  - Description: Improve scanned pages before OCR: deskew, rotation fix, denoise, contrast, binarisation (for the CPU fallback only), border crop.
  - Inputs / Outputs: 300 DPI PNG / preprocessed PNG + `quality_metrics` (blur variance, skew angle, estimated DPI, contrast).
  - Implementation notes: OpenCV: orientation via Tesseract OSD (`pytesseract --psm 0`) or Hough lines; deskew with `minAreaRect`; `fastNlMeansDenoising`; CLAHE; adaptive threshold only for Paddle/Docling (Azure DI does better on greyscale). Laplacian variance < 100 marks the page `low_quality`, which gets surfaced to the user ("rescan recommended"). Keep the transform matrix so bboxes can be mapped back to the original page.
  - Acceptance criteria: Skew corrected within ±0.5° on a 50-page rotated test set. Field-level OCR accuracy on the poor-scan subset improves ≥ 5 points vs raw (measured with UC2.7). Bboxes map back to the original within 3 px.
  - Estimate: 3

- **Task 1.9: Pipeline orchestration & state machine**
  - Description: Celery chain/chord that drives each file and transaction through states, with retries, idempotency and progress events.
  - Inputs / Outputs: `ingest.file` / transaction status `uploaded → scanning → preprocessing → ocr → classifying → extracting → checking → ready_for_review`.
  - Implementation notes: Separate queues (`ingest`, `ocr`, `llm`, `rules`, `screening`) so expensive LLM work can't starve ingestion. `acks_late=True`, idempotent tasks keyed by `(file_id, stage, version)`. Exponential backoff for provider errors. Dead-letter queue. Server-Sent Events to the UI for progress. Transactional outbox for domain events (feeds UC9/UC11).
  - Acceptance criteria: Killing a worker mid-OCR resumes without duplicate rows. Progress updates reach the UI within 2 s. A 10-document set reaches `ready_for_review` in p95 < 4 min.
  - Estimate: 3

- **Task 1.10: De-duplication**
  - Description: Detect identical or near-identical documents within and across transactions (resubmissions, double uploads).
  - Inputs / Outputs: file sha256 + per-page perceptual hash / `duplicate_of` link + warning.
  - Implementation notes: Exact match via sha256. Near-duplicate via `imagehash.phash` per page (Hamming ≤ 6). Cross-transaction duplicates of a B/L are a fraud signal: emit `possible_duplicate_presentation` to UC6.
  - Acceptance criteria: The same B/L uploaded to two transactions raises a flag. Re-uploading an identical file in one transaction is deduplicated with a notice.
  - Estimate: 1

---
### Usecase 2: OCR & layout extraction
**Goal:** Produce accurate text, tables and key-value pairs with bounding boxes and confidence for every page, cross-validated by a second reader, behind a benchmarkable provider interface.
**Tech used:** Azure AI Document Intelligence (`prebuilt-layout`, `prebuilt-invoice`), PyMuPDF, vision LLM via LLMGateway, Docling, PaddleOCR (CPU), rapidfuzz, pandas
**Depends on:** UC0, UC1

- **Task 2.1: Azure Document Intelligence integration**
  - Description: Adapter calling Azure DI `prebuilt-layout` (and `prebuilt-invoice` for invoices) per file, mapped to the canonical layout model.
  - Inputs / Outputs: preprocessed pages or original PDF / `LayoutPage[]` with words, lines, tables, selection marks, key-value pairs.
  - Implementation notes: `azure-ai-documentintelligence` SDK, API version pinned in config. Send the whole PDF (cheaper than per page) with `pages=` for scanned pages only. Regional endpoint per tenant residency (verify DI availability in the target region, e.g. Central India). Store the raw JSON response in object storage (`ocr_raw/{engine}/{page}.json.gz`) for reprocessing. Handle 429 with `Retry-After`.
  - Acceptance criteria: Word-level output with polygons converted to normalised bboxes. 30-page scanned file processed in p95 < 45 s. Raw response retained.
  - Estimate: 3

- **Task 2.2: Native PDF text extraction**
  - Description: For native pages, build the same layout model directly from the PDF text layer, with no OCR cost.
  - Inputs / Outputs: native page / `LayoutPage` (confidence = 1.0 for glyphs).
  - Implementation notes: `page.get_text("rawdict")` gives words, lines and blocks with bboxes. Tables via `page.find_tables()` (PyMuPDF ≥ 1.23). Handle ligatures and mis-mapped fonts (ToUnicode missing gives garbage), and fall back to OCR if the garbage check fails.
  - Acceptance criteria: On 50 native invoices, text matches Azure DI output at ≥ 99.5% character level. Zero external OCR calls for native pages.
  - Estimate: 2

- **Task 2.3: Canonical layout model & bounding-box storage**
  - Description: Define the persisted layout model and the tables for OCR tokens/lines that every downstream citation points into.
  - Inputs / Outputs: adapter output / `ocr_results`, `ocr_lines` rows; full layout JSON in object storage.
  - Implementation notes:
    ```python
    class BBox(BaseModel): page: int; x0: float; y0: float; x1: float; y1: float   # 0..1 relative
    class Span(BaseModel): text: str; bbox: BBox; confidence: float; engine: str
    class LayoutPage(BaseModel):
        page_no: int; width_pt: float; height_pt: float; rotation: int
        lines: list[Span]; words: list[Span]
        tables: list[Table]; kv_pairs: list[KVPair]
        engine: str; engine_version: str
    ```
    Store lines in Postgres (indexed by page, for search and citation lookup). Store words/raw output in object storage. Every extracted field later references `line_ids[]` + a merged bbox.
  - Acceptance criteria: The viewer can highlight any line by ID. Bbox overlay aligns within 2 px at 100% zoom on 20 sample pages, from both engines.
  - Estimate: 2

- **Task 2.4: Vision-LLM second reader**
  - Description: Independently extract the key fields for each document type straight from page images (or PDF), to cross-validate OCR+LLM extraction on critical fields.
  - Inputs / Outputs: page images + document type schema (critical fields only) / `{field: {value, page, approx_bbox, confidence}}`.
  - Implementation notes: Run only on **critical fields** (amounts, currency, dates, LC number, B/L number, ports, vessel, quantities, beneficiary/applicant names) and only when (a) the page is scanned, or (b) primary confidence < threshold, or (c) tenant policy is "always". Uses LLMGateway route `vision_reader`. The model's approximate bbox is advisory; snap it to the nearest OCR line with fuzzy text match.
  - Acceptance criteria: Runs on ≤ 40% of pages in the default policy (cost control). Critical-field disagreement detected on ≥ 95% of seeded OCR errors in the test set.
  - Estimate: 3

- **Task 2.5: Field-level cross-validation & confidence scoring**
  - Description: Combine primary extraction, second reader and OCR confidences into one calibrated confidence per field, and flag fields for human verification.
  - Inputs / Outputs: candidates per field / `extracted_fields.value`, `confidence`, `agreement` ∈ {agree, disagree, single_source}, `needs_review` bool.
  - Implementation notes: Compare normalised values (UC3.6): exact for amounts/dates/codes, `rapidfuzz.token_sort_ratio ≥ 92` for names/addresses. Confidence = calibrated function of (min OCR word confidence in bbox, agreement, schema validation, LLM self-reported certainty bucket). Calibrate with isotonic regression on golden-set data (UC12) so 0.9 really means about 90% correct.
  - Acceptance criteria: On the golden set, fields with confidence ≥ 0.95 are ≥ 99% correct. Fields auto-flagged `needs_review` cover ≥ 90% of actual errors while staying ≤ 15% of all fields.
  - Estimate: 3

- **Task 2.6: CPU fallback OCR (Docling / PaddleOCR)** *(Phase 3, for on-prem)*
  - Description: An OCR engine that runs entirely on CPU, for on-prem or air-gapped deployments and as a degraded-mode fallback.
  - Inputs / Outputs: page image / `LayoutPage`.
  - Implementation notes: Docling (layout + TableFormer) with EasyOCR/RapidOCR backend, or PaddleOCR PP-OCRv4 via ONNX Runtime on CPU. Separate worker image (larger). Expect about 3–8 s/page on 4 vCPU. Queue isolation.
  - Acceptance criteria: Runs with zero outbound network calls. Field accuracy within 5 points of Azure DI on native-quality scans (measured via 2.7). Throughput ≥ 600 pages/hour per 8-vCPU node.
  - Estimate: 3

- **Task 2.7: OCR benchmarking harness**
  - Description: CLI that runs any OCR engine/config over the golden page set and reports character, word and field accuracy, latency and cost.
  - Inputs / Outputs: `eval run-ocr --engine azure_di --set golden_v1` / HTML+CSV report, results stored in `eval_runs`.
  - Implementation notes: Metrics: CER/WER (`jiwer`), field exact match after normalisation, bbox IoU vs annotation, p50/p95 latency, $/page. Slice by quality bucket (good/fair/poor scan), doc type, language. Cache engine outputs by (page hash, engine version).
  - Acceptance criteria: One command compares ≥ 3 engines on 300 pages in < 30 min, with sliced results. Report checked into the PR for any OCR change.
  - Estimate: 3

- **Task 2.8: Stamps, signatures & handwriting detection**
  - Description: Detect presence (not identity) of signatures, stamps/seals and handwritten annotations, which UCP checks need (e.g. a signed invoice if the LC requires it, B/L signed by carrier/master/agent, "on board" notation).
  - Inputs / Outputs: page / `visual_marks[]` {type: signature|stamp|handwriting, bbox, confidence}.
  - Implementation notes: Azure DI style/handwriting flags + vision LLM yes/no with bbox. Don't attempt signature verification. Output feeds rules such as `TD-SIGNED`, `BL-ON-BOARD-NOTATION-DATED`.
  - Acceptance criteria: ≥ 95% recall on signatures/stamps on 100 annotated pages. Missing signature on a required doc is surfaced as a finding with page reference.
  - Estimate: 2

---
### Usecase 3: Document classification & structured data extraction
**Goal:** Identify what each document is, split multi-document files, and extract schema-valid, normalised, evidence-anchored data for each trade document type.
**Tech used:** LLMGateway (structured outputs), Pydantic v2 → JSON Schema, `babel`, `dateparser`, `pycountry`, `iso4217`, UN/LOCODE dataset, `pint`, rapidfuzz, Haiku-class model for classification
**Depends on:** UC0, UC2

- **Task 3.1: Document type taxonomy & page classifier**
  - Description: Classify each page into a document type with confidence, using cheap text features first and a small LLM when needed.
  - Inputs / Outputs: page text (first 1,500 tokens) + layout hints / `{doc_type, confidence, evidence_phrases[]}`.
  - Implementation notes: Taxonomy (v1): `commercial_invoice, proforma_invoice, bill_of_lading, sea_waybill, charter_party_bl, multimodal_transport_doc, air_waybill, road_rail_transport_doc, courier_receipt, insurance_certificate, insurance_policy, certificate_of_origin, packing_list, weight_certificate, inspection_certificate, quality_certificate, phytosanitary_certificate, fumigation_certificate, beneficiary_certificate, bill_of_exchange, shipping_advice, other, unknown`. Stage 1: keyword/regex scorer (e.g. "BILL OF LADING", "SHIPPED ON BOARD", "AIR WAYBILL", "DRAWN UNDER") → confident if score margin is large. Stage 2: Haiku-class model with the prompt in file 04. User can override in the UI; overrides are logged as training signal.
  - Acceptance criteria: ≥ 97% page-level accuracy (macro F1 ≥ 0.95) on the golden set. ≥ 60% of pages resolved by stage 1 (no LLM cost). p95 < 2 s/page.
  - Estimate: 3

- **Task 3.2: Document segmentation (boundaries)**
  - Description: Group consecutive pages into logical documents (one PDF often contains invoice + packing list + B/L, including "page 2 of 3" continuations and B/L originals/copies).
  - Inputs / Outputs: ordered page classifications / `document` rows with `page_range`, `doc_type`, `copy_type` ∈ {original, copy, duplicate, triplicate, non_negotiable}.
  - Implementation notes: Rule-based: start a new doc on a type change, a "Page 1 of N" pattern, a new document number, or a header layout change. LLM tie-breaker only for ambiguous transitions. Detect "ORIGINAL", "DUPLICATE", "COPY", "NON-NEGOTIABLE" stamps for counting originals (UCP Art. 17, LC 46A "3/3 original B/L").
  - Acceptance criteria: ≥ 95% exact-boundary accuracy on 100 multi-document PDFs. Original/copy detection ≥ 95% correct.
  - Estimate: 2

- **Task 3.3: JSON schemas per document type**
  - Description: Pydantic models (source of truth) and generated JSON Schemas for each document type, designed with the domain expert around the fields UCP/ISBP checks need.
  - Inputs / Outputs: ISBP 821 sections + LC field needs / `packages/py-domain/docs/*.py`, `schemas/*.schema.json`.
  - Implementation notes: Every leaf field is `Evidenced[T] = {value: T|None, raw_text: str|None, line_ids: list[str], page: int|None, confidence: float}`, so every value is citable. Priority set: Commercial Invoice, B/L, AWB, Insurance, CoO, Packing List, Bill of Exchange, Inspection Cert, Beneficiary Cert. Others fall back to a generic schema (parties, dates, references, free text). Samples in file 04. `schema_version` on each extraction.
  - Acceptance criteria: Schemas reviewed and signed off by the domain expert. JSON Schema generation is deterministic and checked in CI (diff = fail if not regenerated).
  - Estimate: 4

- **Task 3.4: LLM structured extraction service**
  - Description: Extract the document schema from the OCR layout (text with line IDs), returning values plus the line IDs they came from.
  - Inputs / Outputs: `doc_type`, layout lines as `[L12] text`, tables as markdown with cell IDs / schema-valid JSON.
  - Implementation notes: Prompt sends OCR lines **prefixed with stable line IDs**, and the model must cite `line_ids` for every value (anti-hallucination: a value with no valid line ID is rejected and set to null). Use provider structured outputs (JSON schema mode) through LLMGateway. Long docs: chunk by page, then merge with field-level rules. Prompt caching for the static system + schema prefix. Native PDFs can go straight to text extraction. Vision input only for the second reader (2.4).
  - Acceptance criteria: 100% of responses schema-valid after ≤ 1 repair. Every non-null value has ≥ 1 valid line ID present in the input. Critical-field accuracy ≥ 95% on golden set (MVP), ≥ 98% Phase 2.
  - Estimate: 4

- **Task 3.5: Evidence grounding & verification**
  - Description: Deterministically verify that each extracted value actually appears in its cited lines, and compute its bbox.
  - Inputs / Outputs: extraction + layout / `extracted_fields` rows with `bbox`, `grounding_score`.
  - Implementation notes: For each field: fuzzy-match `raw_text` against the concatenated cited lines (`rapidfuzz.partial_ratio`). For numeric/date fields, also verify the normalised value is derivable from `raw_text`. Grounding < 85 means the value is downgraded and flagged `ungrounded`. Merge cited line bboxes into the field bbox.
  - Acceptance criteria: Seeded hallucinated values (value not on page) are caught 100% in the test set. Bbox present for ≥ 98% of non-null fields.
  - Estimate: 3

- **Task 3.6: Normalisation — dates, amounts, currencies, numbers**
  - Description: Pure-Python normalisers producing canonical values with the parsing rationale recorded.
  - Inputs / Outputs: raw strings / canonical values + `normalization_note`.
  - Implementation notes: Dates → ISO 8601. Handle `12/03/2025` ambiguity using document locale hints, issuer country and the LC (MT700 dates are YYMMDD). Flag ambiguity rather than guess. Per ISBP 821 A11, a date written in any form is acceptable if unambiguous. Amounts → `Decimal` with currency (ISO 4217 via `iso4217`/`pycountry`). Parse `1.234.567,89` vs `1,234,567.89`. Amount in words cross-check (`text2num`/custom for "USD ONE HUNDRED THOUSAND ONLY", including Indian "lakh/crore"). Never use float.
  - Acceptance criteria: 300-case unit test table passes (multiple locales, words-vs-figures, lakh/crore). Ambiguous dates flagged, not silently resolved.
  - Estimate: 3

- **Task 3.7: Normalisation — ports, countries, Incoterms, units, parties**
  - Description: Map free-text places, terms and units to canonical codes for rules and screening.
  - Inputs / Outputs: raw strings / UN/LOCODE, ISO 3166 alpha-2, Incoterms 2020 code + named place, normalised quantity (`pint`), party name/address split.
  - Implementation notes: Ports: UN/LOCODE (load the CSV into a table), alias table + fuzzy match ("NHAVA SHEVA" = "JNPT" = INNSA1). Keep the original wording because UCP checks wording (e.g. a port named in the LC vs the "geographical area" rule in ISBP). Incoterms: regex for `FOB|CFR|CIF|...` + version. Units: MT/KGS/LBS/PCS/CTNS with a conversion table. Party names: strip legal-form noise for matching (keep the raw value for display).
  - Acceptance criteria: ≥ 97% correct LOCODE mapping on 500 port strings from real B/Ls. Unit conversions unit-tested. Unknowns flagged, never dropped.
  - Estimate: 3

- **Task 3.8: Confidence thresholds & human-verification routing**
  - Description: Per-field and per-doc-type thresholds deciding auto-accept vs "verify field" in the workbench, configurable per tenant.
  - Inputs / Outputs: calibrated confidence / `needs_review` flags, verification task list.
  - Implementation notes: Defaults: critical fields 0.95, others 0.85. Rules that depend on an unverified low-confidence field produce findings marked `depends_on_unverified_field` and are re-run automatically after the examiner verifies the field.
  - Acceptance criteria: Editing a flagged field in the UI triggers re-run of only the dependent rules in < 5 s. Thresholds editable by tenant admin, and the change is audited.
  - Estimate: 2

---
### Usecase 4: LC / SWIFT message parsing
**Goal:** Turn MT700 (and related) messages into a versioned, structured LC model, including LLM-assisted conversion of free-text conditions into checkable requirements confirmed by a human.
**Tech used:** Custom `py-swift` parser, Pydantic, LLMGateway, (optional Phase 2) Prowide Core sidecar for SR validation
**Depends on:** UC0, UC3 (normalisers)

- **Task 4.1: SWIFT MT block tokenizer**
  - Description: Parse FIN messages into blocks 1–5 and tag/value pairs, handling multi-line fields, continuation and the X/Z character sets.
  - Inputs / Outputs: raw FIN text (or the bank's export format) / `SwiftMessage(header, app_header, user_header, fields: list[(tag, value)], trailer)`.
  - Implementation notes: Regex on `{1:...}{2:...}{3:...}{4:\r\n:20:...-}`. Tags `:\d{2}[A-Z]?:`. Preserve raw values and line breaks. Accept common bank exports (plain text with or without block headers, Alliance Lite2 RJE).
  - Acceptance criteria: Round-trips 50 sample messages losslessly. Rejects malformed blocks with a positioned error.
  - Estimate: 3

- **Task 4.2: MT700 → LC model mapper**
  - Description: Map MT700 fields into the structured LC model (file 04), with sub-field parsing and validation.
  - Inputs / Outputs: `SwiftMessage` / `LetterOfCredit`.
  - Implementation notes: Key fields: 27 sequence, 40A form, 20 DC number, 23 pre-advice ref, 31C issue date, 40E applicable rules, 31D expiry date+place, 51a applicant bank, 50 applicant, 59 beneficiary, 32B currency/amount, 39A tolerance %, 39C additional amounts, 41a available with/by, 42C/42a/42M/42P drafts and payment terms, 43P partial shipments, 43T transhipment, 44A place of taking in charge/dispatch, 44E port of loading/airport of departure, 44F port of discharge/airport of destination, 44B final destination, 44C latest shipment date, 44D shipment period, 45A goods, 46A documents required, 47A additional conditions, 49G/49H special payment conditions, 71D charges, 48 presentation period, 49 confirmation, 53a reimbursing bank, 78 instructions, 57a advise-through bank, 72Z sender to receiver info. Handle SR-year variants (track the release year in config). Keep `raw` per field.
  - Acceptance criteria: 30 real anonymised MT700s parse with 100% of mandatory fields populated. Field-level unit tests for 31D, 32B, 39A, 42C, 44C/44D, 48.
  - Estimate: 3

- **Task 4.3: MT701 / MT710 / MT720 handling**
  - Description: Merge MT701 continuations into the parent LC. Support advising of a third bank's LC (MT710) and transfers (MT720), with role mapping.
  - Inputs / Outputs: message set / single merged `LetterOfCredit` + `lc_role` (issuing, advising, confirming, transferring).
  - Implementation notes: MT701 by 27 sequence and 20 reference. MT710/720 carry 40B and extra fields (e.g. 52a issuing bank, 21 reference). Transferred LCs may have reduced amount/price/expiry (UCP Art. 38); store both original and transferred terms.
  - Acceptance criteria: An LC split across MT700 + 2× MT701 merges into one 45A/46A/47A. MT720 fields mapped with the transferred amount used for checking.
  - Estimate: 2

- **Task 4.4: MT707 amendments & LC versioning**
  - Description: Apply amendments to produce LC versions, record beneficiary acceptance, and check documents against the correct version.
  - Inputs / Outputs: MT707 (+ MT708 continuation) / `lc_versions` row (version n), diff, `acceptance_status` ∈ {pending, accepted, rejected, deemed_by_presentation}.
  - Implementation notes: SR2018+ MT707 uses 45B/46B/47B with `/ADD/`, `/DELETE/`, `/REPALL/` codes; implement each. 32B/33B increase/decrease amounts, new 31E expiry, 44C changes. Under UCP Art. 10, partial acceptance isn't allowed, and a presentation complying with the amended LC counts as acceptance. The rules engine checks against the selected version, and flags when docs comply only with the unaccepted version.
  - Acceptance criteria: 10 amendment scenarios (add/delete/replace-all, amount increase, expiry extension) produce correct versions and a human-readable diff. The checker uses the version chosen by the examiner (default: latest accepted).
  - Estimate: 3

- **Task 4.5: LLM parsing of 45A / 46A / 47A into checkable conditions**
  - Description: Convert free-text goods descriptions, document requirements and additional conditions into structured, typed conditions the rules engine can evaluate. Non-documentary conditions get classified (UCP Art. 14(h)).
  - Inputs / Outputs: 45A/46A/47A text + LC context / `DocumentRequirement[]`, `Condition[]` each with `source_field`, `source_text_span`, `checkable_by` ∈ {rule, semantic_llm, manual}, `params`.
  - Implementation notes: Example: `"FULL SET 3/3 CLEAN ON BOARD OCEAN BILLS OF LADING MADE OUT TO ORDER OF ISSUING BANK MARKED FREIGHT PREPAID NOTIFY APPLICANT"` → `{doc_type: bill_of_lading, originals_required: 3, full_set: true, clean: true, on_board: true, consignee: {type: to_order_of, party: issuing_bank}, freight: prepaid, notify: applicant}`. Every output condition must quote its exact source span (validated by substring match). Unmapped text is returned as `residual_text` so nothing is silently lost. Condition types library (~40): `doc_required`, `originals_count`, `copies_count`, `issuer_must_be`, `must_show_text`, `must_be_signed`, `must_be_legalized`, `insurance_coverage_pct`, `insurance_risks`, `max_age_days`, `goods_origin`, `vessel_age_max`, `third_party_docs_acceptable`, `non_documentary` …
  - Acceptance criteria: On 50 LCs annotated by the domain expert, condition recall ≥ 95% and precision ≥ 90%. 100% of conditions carry a valid source span. Residual text always shown to the examiner.
  - Estimate: 4

- **Task 4.6: Human confirmation of parsed LC conditions**
  - Description: UI/API step where the examiner (or corporate in pre-check) reviews and edits parsed conditions before checking. The confirmed set gets frozen per LC version.
  - Inputs / Outputs: parsed conditions / `confirmed_conditions` with `confirmed_by`, `confirmed_at`.
  - Implementation notes: Side-by-side: MT text with highlighted spans ↔ condition cards. Edits captured as feedback (UC7.7). Checking can run on unconfirmed conditions, but the report is watermarked "conditions unconfirmed".
  - Acceptance criteria: Confirming an LC with 15 conditions takes < 3 min in usability test. Edits audited.
  - Estimate: 2

- **Task 4.7: Non-SWIFT LC input (manual entry / LC PDF)**
  - Description: Support corporates who only have the LC as a PDF or email, and banks keying an LC manually.
  - Inputs / Outputs: LC PDF or form entry / `LetterOfCredit` (source = pdf|manual).
  - Implementation notes: Reuse UC2/UC3. Add a `letter_of_credit` doc type whose extraction schema is the LC model. Form with MT700 field labels for manual entry.
  - Acceptance criteria: An LC PDF in MT700 print format is extracted with ≥ 95% field accuracy. Manual form validates mandatory fields.
  - Estimate: 2

- **Task 4.8: Outbound message generation (MT734 / MT750 / MT752)** *(Phase 2)*
  - Description: Generate refusal (MT734), discrepancy advice (MT750) and authorisation (MT752) drafts from the final examiner decision, for the bank to send through its SWIFT interface.
  - Inputs / Outputs: final decision + accepted discrepancies / FIN text draft + PDF.
  - Implementation notes: MT734 field 77J discrepancies and 77B disposal of documents (UCP Art. 16(c)(iii) options: holding pending waiver / holding until further instructions / returning / acting per prior instructions). Respect field length limits (77J: 70 lines × 50 chars) with continuation. Never auto-send; the user must approve.
  - Acceptance criteria: Generated MT734 passes a format validator (Prowide sidecar or SWIFT SR rules). Discrepancy text traceable to findings.
  - Estimate: 2
