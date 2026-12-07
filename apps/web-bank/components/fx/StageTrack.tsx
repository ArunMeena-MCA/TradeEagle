"use client";
import { motion } from "motion/react";
import type { VerificationDocSummary } from "@tradeeagle/api-client";
import { cn, fmtDateTime } from "@tradeeagle/ui";
import { STAGES, STAGE_INDEX, docStage } from "@/lib/stages";

type TrackDoc = Pick<VerificationDocSummary, "stage" | "status" | "stage_at">;

function tone(d: TrackDoc) {
  if (d.status === "failed") return "bad";
  if (d.status === "suspicious") return "bad";
  if (d.status === "verified") return "ok";
  return "accent";
}

/**
 * Compact per-document pipeline tracker: one node per step, the current one pulsing.
 * A failed document stops (red) at the step it failed in.
 */
export function StageTrack({ doc, className }: { doc: TrackDoc; className?: string }) {
  const current = STAGE_INDEX[docStage(doc)] ?? 0;
  const t = tone(doc);
  const finished = doc.status === "verified" || doc.status === "suspicious";
  const failed = doc.status === "failed";
  const color = `rgb(var(--${t}))`;
  return (
    <div
      className={cn("flex items-center", className)}
      title={`${STAGES[current].label}${failed ? " — failed here" : ""}${doc.stage_at ? ` · ${fmtDateTime(doc.stage_at)}` : ""}`}
    >
      {STAGES.map((s, i) => {
        const done = i < current || (finished && i === current);
        const active = i === current && !finished;
        return (
          <div key={s.key} className="flex items-center">
            {i > 0 && (
              <span className="relative h-px w-3 overflow-hidden bg-line/15 sm:w-4">
                <motion.span
                  className="absolute inset-y-0 left-0"
                  style={{ background: color }}
                  initial={false}
                  animate={{ width: i <= current ? "100%" : "0%" }}
                  transition={{ duration: 0.45, ease: "easeOut" }}
                />
              </span>
            )}
            <span className="relative flex h-2.5 w-2.5 items-center justify-center">
              {active && !failed && (
                <span className="absolute inset-0 rounded-full animate-pulse-ring" style={{ background: color }} />
              )}
              <motion.span
                className="relative block rounded-full"
                initial={false}
                animate={{
                  width: active ? 10 : 7,
                  height: active ? 10 : 7,
                  backgroundColor: done || active ? color : "rgb(var(--line) / 0.25)",
                  boxShadow: active ? `0 0 10px ${color}` : "0 0 0 transparent",
                }}
                transition={{ type: "spring", stiffness: 300, damping: 22 }}
              />
            </span>
          </div>
        );
      })}
    </div>
  );
}
