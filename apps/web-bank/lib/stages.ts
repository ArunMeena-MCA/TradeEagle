import { BadgeCheck, Braces, Inbox, ScanText, ShieldCheck, Tags, type LucideIcon } from "lucide-react";
import type { VerificationDocSummary, VerificationStage } from "@tradeeagle/api-client";

export interface StageMeta {
  key: VerificationStage;
  label: string;
  /** What happens in this step, for tooltips and the pipeline legend. */
  detail: string;
  icon: LucideIcon;
}

/** The verification pipeline, in order. Mirrors te_engine.verification (stage column). */
export const STAGES: StageMeta[] = [
  { key: "queued", label: "Queued", detail: "Uploaded, scanned and waiting for a worker", icon: Inbox },
  { key: "reading", label: "Reading", detail: "Native text layer, or OCR for scanned pages", icon: ScanText },
  { key: "classifying", label: "Classifying", detail: "Pages split into documents and identified", icon: Tags },
  { key: "extracting", label: "Extracting", detail: "AI extraction, every value grounded on the page", icon: Braces },
  { key: "checking", label: "Checking", detail: "Rulebook and cross-document checks", icon: ShieldCheck },
  { key: "done", label: "Verdict", detail: "Verified or suspicious, with evidence", icon: BadgeCheck },
];

export const STAGE_INDEX: Record<VerificationStage, number> = Object.fromEntries(
  STAGES.map((s, i) => [s.key, i]),
) as Record<VerificationStage, number>;

export function stageMeta(stage: VerificationStage | null | undefined): StageMeta {
  return STAGES[STAGE_INDEX[stage ?? "queued"] ?? 0];
}

/** Effective stage of a document for display: a finished document is at "done" even if older rows lack the field. */
export function docStage(d: Pick<VerificationDocSummary, "stage" | "status">): VerificationStage {
  if (d.status === "verified" || d.status === "suspicious") return "done";
  return d.stage ?? "queued";
}
