"use client";
import type {
  BBox,
  CheckEvidence,
  RuleOutcome,
  VDocType,
  VerificationDocSummary,
  VerificationStatus,
} from "@tradeeagle/api-client";
import { Check, Eye, TriangleExclamationPoint, X } from "lucide-react";
import { cn, fmtDateTime, fmtMoney, fmtPct } from "@tradeeagle/ui";

export const VDOC_TYPE_LABELS: Record<VDocType, string> = {
  documentary_credit: "Documentary credit (MT700)",
  lc_application: "LC application",
  proforma_invoice: "Proforma invoice",
  import_permit: "Import permit",
  trade_licence: "Trade licence",
  board_resolution: "Board resolution",
  commercial_invoice: "Commercial invoice",
  packing_list: "Packing list",
  bill_of_lading: "Bill of lading",
  air_waybill: "Air waybill",
  insurance_document: "Insurance document",
  certificate_of_origin: "Certificate of origin",
  inspection_certificate: "Inspection certificate",
  draft_bill_of_exchange: "Draft / bill of exchange",
  beneficiary_certificate: "Beneficiary certificate",
  weight_list: "Weight list",
  other: "Other",
};

export function vdocTypeLabel(t: string | null | undefined): string {
  if (!t) return "Document";
  if (t === "pack") return "Whole pack";
  return (VDOC_TYPE_LABELS as Record<string, string>)[t] ?? t.replace(/_/g, " ");
}

export const IN_PROGRESS: VerificationStatus[] = ["queued", "processing"];

export function isInProgress(status: VerificationStatus): boolean {
  return IN_PROGRESS.includes(status);
}

/** Colours (hex) for overlays per check outcome. */
export const OUTCOME_COLORS: Record<RuleOutcome, string> = {
  fail: "#e11d48",
  warn: "#d97706",
  manual: "#7c3aed",
  pass: "#059669",
  na: "#64748b",
};

/** Same outcomes as theme tokens, for UI chrome on the dark surface. */
export const OUTCOME_TOKENS: Record<RuleOutcome, string> = {
  fail: "bad",
  warn: "warn",
  manual: "manual",
  pass: "ok",
  na: "faint",
};

export const FIELD_COLOR = "#0891b2";
export const FIELD_REVIEW_COLOR = "#d97706";
export const OCR_LOW_CONFIDENCE = 0.8;

/** Whether this row is one logical document carved out of a larger multi-document file. */
export function isPartOfFile(d: Pick<VerificationDocSummary, "page_from" | "page_to" | "file_page_count">): boolean {
  return d.page_from !== 1 || d.page_to !== d.file_page_count;
}

export function pageRangeLabel(from: number, to: number): string {
  return from === to ? `p.${from}` : `p.${from}–${to}`;
}

export function keyFieldsLine(d: VerificationDocSummary): string {
  const k = d.key_fields;
  const parts = [
    k.document_number,
    k.issue_date,
    k.amount ? fmtMoney(k.amount, k.currency) : k.currency,
    k.party,
  ].filter((x): x is string => !!x && x.trim() !== "");
  return parts.length ? parts.join(" · ") : "—";
}

/** Link to a document detail page, optionally flashing a page/bbox there. */
export function documentHref(id: string, page?: number | null, bbox?: BBox | null): string {
  const qs = new URLSearchParams();
  if (page) qs.set("page", String(page));
  if (bbox && bbox.length === 4) qs.set("bbox", bbox.map((v) => +v.toFixed(5)).join(","));
  const s = qs.toString();
  return `/dashboard/documents/${id}${s ? `?${s}` : ""}`;
}

export function parseBBoxParam(v: string | null): BBox | null {
  if (!v) return null;
  const parts = v.split(",").map(Number);
  return parts.length === 4 && parts.every((n) => Number.isFinite(n)) ? (parts as BBox) : null;
}

export function evidenceLabel(ev: CheckEvidence): string {
  const where = [ev.doc_type ? vdocTypeLabel(ev.doc_type) : ev.filename, ev.page_no ? `p.${ev.page_no}` : null]
    .filter(Boolean)
    .join(" ");
  const what = ev.field ?? "";
  return [where || "Evidence", what].filter(Boolean).join(" · ");
}

// ------------------------------------------------------------------ status pill

const PILL: Record<VerificationStatus, { cls: string; dot: string }> = {
  verified: { cls: "border-ok/40 bg-ok/15 text-ok shadow-[0_0_18px_-6px_rgb(var(--ok))]", dot: "bg-ok" },
  suspicious: { cls: "border-bad/45 bg-bad/15 text-bad shadow-[0_0_18px_-6px_rgb(var(--bad))]", dot: "bg-bad" },
  processing: { cls: "border-accent/40 bg-accent/10 text-accent", dot: "bg-accent" },
  queued: { cls: "border-line/20 bg-haze/[0.04] text-muted", dot: "bg-faint" },
  failed: { cls: "border-warn/40 bg-warn/10 text-warn", dot: "bg-warn" },
};

const TAG_LABELS: Record<VerificationStatus, string> = {
  verified: "Verified",
  suspicious: "Suspicious",
  processing: "Processing",
  queued: "Queued",
  failed: "Failed",
};

export function statusLabel(s: VerificationStatus): string {
  return TAG_LABELS[s] ?? s;
}

/**
 * Verification status pill. A human review overrides colour/label; the system verdict is then
 * shown struck-through (when it differs) and in the tooltip.
 */
export function VerificationTag({
  status,
  review,
  size = "sm",
  className,
}: {
  status: VerificationStatus;
  review?: VerificationDocSummary["review"];
  size?: "sm" | "lg";
  className?: string;
}) {
  const effective: VerificationStatus = review ? review.decision : status;
  const differs = !!review && review.decision !== status;
  const title = review
    ? `Reviewed: ${statusLabel(review.decision)} by ${review.by} on ${fmtDateTime(review.at)}
System verdict: ${statusLabel(status)}
Note: ${review.note}`
    : `System verdict: ${statusLabel(status)}`;
  const p = PILL[effective];
  const live = effective === "processing" || effective === "queued";
  return (
    <span className={cn("inline-flex flex-wrap items-center gap-1.5", className)} title={title}>
      <span
        className={cn(
          "inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border font-medium",
          size === "lg" ? "px-3 py-1 text-xs" : "px-2 py-0.5 text-[11px] leading-4",
          p.cls,
        )}
      >
        <span className="relative flex h-1.5 w-1.5">
          {live && <span className={cn("absolute inset-0 rounded-full animate-pulse-ring", p.dot)} />}
          <span className={cn("relative h-1.5 w-1.5 rounded-full", p.dot)} />
        </span>
        {statusLabel(effective)}
      </span>
      {differs && (
        <span className={cn("whitespace-nowrap text-faint line-through", size === "lg" ? "text-xs" : "text-[10px]")}>
          {statusLabel(status)}
        </span>
      )}
      {review && (
        <span
          className={cn(
            "whitespace-nowrap rounded-full border border-accent2/40 bg-accent2/15 px-2 font-medium text-accent2",
            size === "lg" ? "py-0.5 text-[11px]" : "text-[10px] leading-4",
          )}
        >
          Reviewed
        </span>
      )}
    </span>
  );
}

export function ScoreBar({ score, className }: { score: number | null; className?: string }) {
  if (score === null || score === undefined) return <span className={cn("text-faint", className)}>—</span>;
  const pct = Math.max(0, Math.min(1, score));
  const color = pct >= 0.9 ? "bg-ok" : pct >= 0.7 ? "bg-warn" : "bg-bad";
  return (
    <span className={cn("flex items-center gap-1.5", className)} title={`Score ${fmtPct(score)}`}>
      <span className="inline-block h-1.5 w-14 overflow-hidden rounded-full bg-haze/[0.08]">
        <span className={cn("block h-full rounded-full", color)} style={{ width: `${pct * 100}%` }} />
      </span>
      <span className="w-8 text-right font-mono tabular-nums text-muted">{fmtPct(score, 0)}</span>
    </span>
  );
}

export function EyeIcon({ className }: { className?: string }) {
  return <Eye size={12} strokeWidth={2} className={className} aria-hidden="true" />;
}

export function CheckCounts({ counts }: { counts: VerificationDocSummary["counts"] }) {
  const cell = (n: number, active: string) => (n > 0 ? active : "text-faint/60");
  return (
    <span className="flex items-center gap-2.5 whitespace-nowrap font-mono text-[11px] tabular-nums">
      <span className={cn("inline-flex items-center gap-0.5", cell(counts.passed, "text-ok"))} title={`${counts.passed} checks passed`}>
        <Check size={11} strokeWidth={2.5} /> {counts.passed}
      </span>
      <span className={cn("inline-flex items-center gap-0.5", cell(counts.failed, "font-semibold text-bad"))} title={`${counts.failed} checks failed`}>
        <X size={11} strokeWidth={2.5} /> {counts.failed}
      </span>
      <span className={cn("inline-flex items-center gap-0.5", cell(counts.warnings, "font-semibold text-warn"))} title={`${counts.warnings} warnings`}>
        <TriangleExclamationPoint size={11} strokeWidth={2.2} /> {counts.warnings}
      </span>
      <span className={cn("inline-flex items-center gap-0.5", cell(counts.manual, "text-manual"))} title={`${counts.manual} to check manually`}>
        <EyeIcon /> {counts.manual}
      </span>
    </span>
  );
}
