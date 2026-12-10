// Types mirroring docs/api-contract-verification.md (TradeEagle API v1, document verification).
// Keep this file in lock-step with the contract; the backend implements exactly this.

export type Uuid = string;
/** ISO-8601 UTC timestamp */
export type IsoDateTime = string;
/** ISO date (YYYY-MM-DD) */
export type IsoDate = string;
/** Decimal amount transported as a string to avoid float loss */
export type DecimalString = string;
/** [x0, y0, x1, y1] normalised to 0–1 of the page, origin top-left */
export type BBox = [number, number, number, number];

export interface Page<T> {
  items: T[];
  total: number;
}

// ---------------------------------------------------------------- Auth

/** Only the examiner role exists for now; more roles will be added as the platform grows. */
export type Role = "examiner";
export const ROLES: Role[] = ["examiner"];

export interface DevTokenRequest {
  email: string;
  roles: Role[];
  /** default "demo-bank" */
  tenant_slug?: string;
}

export interface DevTokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
}

export interface Me {
  user_id: Uuid;
  email: string;
  display_name: string;
  roles: Role[];
  tenant: { id: Uuid; slug: string; name: string; type: "bank" | "platform" };
}

// ---------------------------------------------------------------- Errors

export interface ApiErrorBody {
  error: { code: string; message: string; details?: unknown };
}

export interface HealthResponse {
  status?: string;
  [k: string]: unknown;
}

// ---------------------------------------------------------------- Document verification (/dashboard)
// Mirrors docs/api-contract-verification.md.

export type VerificationStatus = "queued" | "processing" | "verified" | "suspicious" | "failed";
export const VERIFICATION_STATUSES: VerificationStatus[] = ["queued", "processing", "verified", "suspicious", "failed"];
export type VerificationStage = "queued" | "reading" | "classifying" | "extracting" | "checking" | "done";
export const VERIFICATION_STAGES: VerificationStage[] = ["queued", "reading", "classifying", "extracting", "checking", "done"];
/** `na` = not applicable (hidden by default). */
export type RuleOutcome = "pass" | "fail" | "warn" | "manual" | "na";
export type RuleSeverity = "critical" | "major" | "minor" | "info";

export type VDocType =
  | "documentary_credit"
  | "lc_application"
  | "proforma_invoice"
  | "import_permit"
  | "trade_licence"
  | "board_resolution"
  | "commercial_invoice"
  | "packing_list"
  | "bill_of_lading"
  | "air_waybill"
  | "insurance_document"
  | "certificate_of_origin"
  | "inspection_certificate"
  | "draft_bill_of_exchange"
  | "beneficiary_certificate"
  | "weight_list"
  | "other";

export interface VerificationPackCounts {
  documents: number;
  verified: number;
  suspicious: number;
  processing: number;
  failed: number;
}

export interface VerificationPackReference {
  lc_number: string | null;
  applicant: string | null;
  beneficiary: string | null;
  currency: string | null;
  amount: DecimalString | null;
}

export interface VerificationPack {
  id: Uuid;
  name: string;
  created_at: IsoDateTime;
  counts: VerificationPackCounts;
  /** From the LC application in the pack, if present. */
  reference: VerificationPackReference | null;
}

export interface VerificationReview {
  decision: "verified" | "suspicious";
  note: string;
  by: string;
  at: IsoDateTime;
}

export interface VerificationKeyFields {
  document_number: string | null;
  issue_date: string | null;
  amount: DecimalString | null;
  currency: string | null;
  party: string | null;
}

export interface VerificationDocSummary {
  id: Uuid;
  pack_id: Uuid;
  pack_name: string;
  filename: string;
  page_from: number;
  page_to: number;
  file_page_count: number;
  doc_type: VDocType;
  /** e.g. "Commercial invoice" */
  doc_type_label: string;
  /** 0-1 */
  doc_type_confidence: number;
  status: VerificationStatus;
  /** Live pipeline step while processing; "done" once checked. A failed document keeps the step it failed at. */
  stage: VerificationStage;
  stage_at: IsoDateTime | null;
  /** Share of applicable checks passed, 0-1. */
  score: number | null;
  counts: { passed: number; failed: number; warnings: number; manual: number };
  /** One-line reason, e.g. "2 checks failed: amount exceeds LC ..." */
  headline: string | null;
  key_fields: VerificationKeyFields;
  /** Human override. */
  review: VerificationReview | null;
  error: string | null;
  uploaded_at: IsoDateTime;
  verified_at: IsoDateTime | null;
}

export interface OcrLine {
  key: string;
  text: string;
  bbox: BBox;
  confidence: number;
}

export interface OcrPage {
  page_no: number;
  width_pt: number;
  height_pt: number;
  text_source: "native" | "scanned";
  engine: string;
  mean_confidence: number;
  lines: OcrLine[];
}

export interface ExtractedValue {
  name: string;
  label: string;
  raw: string | null;
  value: unknown;
  page_no: number | null;
  bbox: BBox | null;
  confidence: number;
  grounding_score: number;
  needs_review: boolean;
}

export interface CheckEvidence {
  document_id: Uuid | null;
  filename: string | null;
  doc_type: string | null;
  field: string | null;
  value: unknown;
  page_no: number | null;
  bbox: BBox | null;
}

export interface CheckResult {
  rule_id: string;
  title: string;
  category: string;
  severity: RuleSeverity;
  outcome: RuleOutcome;
  message: string;
  refs: string[];
  evidence: CheckEvidence[];
}

export interface ManualCheck {
  id: string;
  title: string;
  why: string;
  how: string;
  /** e.g. "Chamber of Commerce e-CO verification portal" */
  external_source: string | null;
}

export interface VerificationFileInfo {
  mime: string;
  size_bytes: number;
  sha256: string;
  producer: string | null;
  creator: string | null;
  created: string | null;
  modified: string | null;
  incremental_updates: number;
  text_source: "native" | "scanned" | "mixed";
  ocr_engine: string;
  ocr_confidence: number;
}

export interface VerificationDocDetail extends VerificationDocSummary {
  file_info: VerificationFileInfo;
  /** Only this document's pages. */
  pages: OcrPage[];
  /** Includes line items as "line_items[0].amount" etc. */
  fields: ExtractedValue[];
  /** Ordered: fail, warn, manual, pass, na. */
  results: CheckResult[];
  manual_checks: ManualCheck[];
  extraction: { provider: string; model: string } | null;
}

export interface RulebookEntry {
  id: string;
  title: string;
  category: string;
  severity: RuleSeverity;
  applies_to: VDocType[] | ["pack"];
  description: string;
  refs: string[];
}

export interface VerificationUploadResponse {
  pack: VerificationPack;
  documents: VerificationDocSummary[];
  rejected: { filename: string; reason: string }[];
}

export interface VerificationDocListParams {
  /** One status or several (sent comma-separated). */
  status?: VerificationStatus | VerificationStatus[] | "";
  pack_id?: string;
  q?: string;
  /** ISO-8601 instant; documents uploaded at or after it. */
  uploaded_from?: string;
  /** ISO-8601 instant; documents uploaded before it (exclusive). */
  uploaded_to?: string;
  limit?: number;
  offset?: number;
}

export interface VerificationCountsParams {
  pack_id?: string;
  uploaded_from?: string;
  uploaded_to?: string;
}

export interface VerificationUploadParams {
  pack_id?: string | null;
  /** Used to create a new pack when `pack_id` is absent. */
  pack_name?: string | null;
  /** Process synchronously (dev/tests). */
  wait?: boolean;
}

export interface VerificationReviewRequest {
  decision: "verified" | "suspicious";
  note: string;
}

// ------------------------------------------------------------------ AI usage (GET /ai-usage/*)

/** One row per LLM attempt; repair retries and fallbacks are separate calls. */
export type LlmCallStatus = "ok" | "fallback_ok" | "schema_error" | "provider_error" | "refused";
export const LLM_FAILED_STATUSES: LlmCallStatus[] = ["schema_error", "provider_error", "refused"];

export interface LlmUsageAgg {
  calls: number;
  failed: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  avg_latency_ms: number;
}

export interface LlmFailureReason {
  status: LlmCallStatus;
  /** First line of the error with long ids masked, so identical failures group together. */
  reason: string;
  calls: number;
  last_at: IsoDateTime | null;
  example_call_id: Uuid;
  routes: string[];
  models: string[];
}

export interface AiUsageSummary {
  window: { days: number | null; from: IsoDateTime | null; to: IsoDateTime; granularity: "hour" | "day"; truncated: boolean };
  provider_default: string;
  totals: {
    calls: number;
    succeeded: number;
    failed: number;
    input_tokens: number;
    output_tokens: number;
    cache_read_tokens: number;
    total_tokens: number;
    cost_usd: number;
    avg_latency_ms: number;
    p95_latency_ms: number;
    documents: number;
  };
  by_status: { status: LlmCallStatus; calls: number }[];
  by_route: (LlmUsageAgg & { route: string })[];
  by_model: (LlmUsageAgg & { provider: string; model: string })[];
  failure_reasons: LlmFailureReason[];
  timeline: (LlmUsageAgg & { bucket: string })[];
}

export interface LlmCallSummary {
  id: Uuid;
  created_at: IsoDateTime;
  route: string;
  provider: string;
  model: string;
  prompt_id: string;
  prompt_version: string;
  status: LlmCallStatus;
  ok: boolean;
  error: string | null;
  failure_reason: string | null;
  input_tokens: number;
  output_tokens: number;
  cache_read_tokens: number;
  total_tokens: number;
  cost_usd: number;
  latency_ms: number;
  document: {
    id: Uuid;
    filename: string;
    doc_type: string;
    doc_type_label: string;
    status: VerificationStatus;
    pack_id: Uuid;
    pack_name: string;
  } | null;
}

export interface LlmCallDetail extends LlmCallSummary {
  prompt_hash: string;
  redaction_summary: Record<string, number>;
  /** Redacted prompt as sent (PII replaced by placeholders). */
  request: string | null;
  /** Raw model output as returned (redacted). */
  response: string | null;
  payload_error: string | null;
}

export interface LlmCallListParams {
  /** 0 = all time. */
  days?: number;
  /** Comma list of statuses, or the groups "ok" / "failed". */
  status?: string;
  route?: string;
  model?: string;
  document_id?: string;
  q?: string;
  limit?: number;
  offset?: number;
}
