# Document Verification API (v1) — powers the `/dashboard` page

Same conventions as `docs/api-contract.md`: base `${API_URL}/api/v1`, bearer auth, `{error:{code,message}}` errors,
UUID ids, ISO dates, money as decimal **strings**, bboxes `[x0,y0,x1,y1]` normalised 0–1 (origin top-left).
`page_no` is always the page number **within the uploaded file** (1-based).

Concept: documents are uploaded into a **pack** (one trade deal). Each uploaded file is read (OCR / text layer),
split into logical documents (a multi-document PDF becomes several rows), classified, extracted, and then checked
against the **rulebook**: rules on the document itself plus cross-checks against the other documents in the same
pack (the LC application in the pack is the reference for LC terms). Each document ends up **verified** or
**suspicious**; every check explains why, with evidence on the page.

## Types

```ts
type VerificationStatus = "queued" | "processing" | "verified" | "suspicious" | "failed";
type RuleOutcome = "pass" | "fail" | "warn" | "manual" | "na";   // na = not applicable (hidden by default)
type RuleSeverity = "critical" | "major" | "minor" | "info";

type VDocType = "lc_application" | "proforma_invoice" | "import_permit" | "trade_licence" | "board_resolution"
  | "commercial_invoice" | "packing_list" | "bill_of_lading" | "air_waybill" | "insurance_document"
  | "certificate_of_origin" | "inspection_certificate" | "draft_bill_of_exchange" | "beneficiary_certificate"
  | "weight_list" | "other";

type VerificationPack = {
  id: string; name: string; created_at: string;
  counts: { documents: number; verified: number; suspicious: number; processing: number; failed: number };
  reference: { lc_number: string | null; applicant: string | null; beneficiary: string | null;
               currency: string | null; amount: string | null } | null;   // from the LC application, if present
};

type VerificationDocSummary = {
  id: string; pack_id: string; pack_name: string;
  filename: string; page_from: number; page_to: number; file_page_count: number;
  doc_type: VDocType; doc_type_label: string;          // e.g. "Commercial invoice"
  doc_type_confidence: number;                         // 0-1
  status: VerificationStatus;
  stage: "queued" | "reading" | "classifying" | "extracting" | "checking" | "done";  // live step; failed keeps its step
  stage_at: string | null;
  score: number | null;                                // share of applicable checks passed, 0-1
  counts: { passed: number; failed: number; warnings: number; manual: number };
  headline: string | null;                             // one-line reason, e.g. "2 checks failed: amount exceeds LC ..."
  key_fields: { document_number: string | null; issue_date: string | null; amount: string | null;
                currency: string | null; party: string | null };
  review: { decision: "verified" | "suspicious"; note: string; by: string; at: string } | null;  // human override
  error: string | null;
  uploaded_at: string; verified_at: string | null;
};

type OcrLine = { key: string; text: string; bbox: [number, number, number, number]; confidence: number };
type OcrPage = { page_no: number; width_pt: number; height_pt: number; text_source: "native" | "scanned";
                 engine: string; mean_confidence: number; lines: OcrLine[] };

type ExtractedValue = { name: string; label: string; raw: string | null; value: unknown;
  page_no: number | null; bbox: [number, number, number, number] | null;
  confidence: number; grounding_score: number; needs_review: boolean };

type CheckEvidence = { document_id: string | null; filename: string | null; doc_type: string | null;
  field: string | null; value: unknown; page_no: number | null; bbox: [number, number, number, number] | null };

type CheckResult = { rule_id: string; title: string; category: string; severity: RuleSeverity;
  outcome: RuleOutcome; message: string; refs: string[]; evidence: CheckEvidence[] };

type ManualCheck = { id: string; title: string; why: string; how: string;
  external_source: string | null };   // e.g. "Chamber of Commerce e-CO verification portal"

type VerificationDocDetail = VerificationDocSummary & {
  file_info: { mime: string; size_bytes: number; sha256: string; producer: string | null; creator: string | null;
               created: string | null; modified: string | null; incremental_updates: number;
               text_source: "native" | "scanned" | "mixed"; ocr_engine: string; ocr_confidence: number };
  pages: OcrPage[];                    // only this document's pages
  fields: ExtractedValue[];            // includes line items as "line_items[0].amount" etc.
  results: CheckResult[];              // ordered: fail, warn, manual, pass, na
  manual_checks: ManualCheck[];
  extraction: { provider: string; model: string } | null;
};

type RulebookEntry = { id: string; title: string; category: string; severity: RuleSeverity;
  applies_to: VDocType[] | ["pack"]; description: string; refs: string[] };
```

## Endpoints

- `GET  /verification/packs` → `VerificationPack[]` (newest first)
- `POST /verification/packs` body `{ name: string }` → `VerificationPack` (201)
- `POST /verification/documents` multipart: `files` (repeatable; PDF/JPEG/PNG/TIFF/ZIP), optional `pack_id`,
  optional `pack_name` (creates a new pack when `pack_id` is absent; default name "Pack <date time>"),
  optional query `wait=true` (process synchronously; dev/tests) →
  `{ pack: VerificationPack; documents: VerificationDocSummary[]; rejected: { filename: string; reason: string }[] }`.
  Documents start as `queued`/`processing`; poll the list until none are queued/processing.
- `GET  /verification/documents?status=&pack_id=&q=&limit=100&offset=0` → `{ items: VerificationDocSummary[]; total: number }`
  (`status` may be comma-separated; `q` matches filename, doc number, party)
- `GET  /verification/documents/{id}` → `VerificationDocDetail`
- `GET  /verification/documents/{id}/file` → original file bytes (`application/pdf`); jump the viewer to `page_from`
- `POST /verification/documents/{id}/review` body `{ decision: "verified" | "suspicious"; note: string }` → `VerificationDocSummary`
  (note required; audited)
- `POST /verification/documents/{id}/retry` → `{ status: "queued" | "done" }` — read this document again from scratch
  (OCR + AI extraction; a multi-document file is re-read as a whole) and re-check its pack. 422 while it is
  queued/processing. Uses AI quota.
- `DELETE /verification/documents/{id}` → `{ deleted: true; pack: VerificationPack | null }` — removes one logical
  document (other parts of the same file stay; the stored file goes with its last part) and re-checks the rest of
  the pack. 422 while it is queued/processing. Audited.
- `POST /verification/packs/{id}/reverify` → `{ status: "queued" | "done" }` (re-runs the rules on the whole pack)
- `DELETE /verification/packs/{id}` → `{ deleted: true; documents: number }` — removes the pack, all its documents
  and stored files. 422 while any of its documents is queued/processing. Audited.
- `GET  /verification/rules` → `RulebookEntry[]`

All timestamps are ISO-8601 with an explicit UTC offset.

## AI usage (`/ai-usage`, powers `/dashboard/ai-usage`)

One `llm_calls` row per attempt: a schema repair retry or a fallback model is its own call. Each call made while
reading a document carries that document's id (`llm_calls.transaction_id`).

Call states: `ok` · `fallback_ok` (a fallback model answered) · `schema_error` (answer did not match the JSON
schema; one repair retry follows) · `provider_error` (quota / rate limit, timeout, auth, outage) · `refused`.

- `GET /ai-usage/summary?days=7` (`days=0` = all time) → `AiUsageSummary`: totals (calls, succeeded, failed,
  input / output / cache-read tokens, estimated cost, avg and p95 latency, documents), `by_status`, `by_route`,
  `by_model`, `failure_reasons` (errors grouped by their first line with long ids masked, newest example call id),
  and `timeline` (every hour for `days <= 2`, else every day of the window, empty buckets included).
- `GET /ai-usage/calls?days=&status=&route=&model=&document_id=&q=&limit=&offset=` → `Page<LlmCallSummary>`,
  newest first. `status` is a comma list or the groups `ok` / `failed`; `q` matches error text, model, prompt id
  and filename.
- `GET /ai-usage/calls/{id}` → `LlmCallDetail`: the summary plus `prompt_hash`, `redaction_summary` and the
  redacted `request` / `response` text (capped at 20 000 characters each).

Role: `examiner` (the only role) for everything above.
