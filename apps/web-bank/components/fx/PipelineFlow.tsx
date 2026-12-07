"use client";
import { useEffect, useRef, useState } from "react";
import { motion } from "motion/react";
import type { VerificationStage } from "@tradeeagle/api-client";
import { cn } from "@tradeeagle/ui";
import { STAGES } from "@/lib/stages";
import { AnimatedNumber } from "./AnimatedNumber";

export interface PipelineState {
  /** Documents currently in each in-flight step (queued … checking). */
  inFlight: Partial<Record<VerificationStage, number>>;
  verified: number;
  suspicious: number;
  failed: number;
}

/**
 * The live verification pipeline: every step of the platform as a node, with documents flowing between them.
 * Counts update as the backend commits each step; connectors stream particles while work is moving.
 */
export function PipelineFlow({ state, scopeLabel }: { state: PipelineState; scopeLabel: string }) {
  const total = STAGES.slice(0, -1).reduce((n, s) => n + (state.inFlight[s.key] ?? 0), 0);
  const firstBusy = STAGES.findIndex((s) => (state.inFlight[s.key] ?? 0) > 0);
  const lastBusy = STAGES.reduce((acc, s, i) => ((state.inFlight[s.key] ?? 0) > 0 ? i : acc), -1);
  const { ref, layout } = useFlowLayout();
  const row = layout === "row";

  return (
    <section className="glass-strong edge-glow relative overflow-hidden p-5 sm:p-6">
      <style>{`
        @keyframes te-travel { 0% { left: -6%; opacity: 0 } 15% { opacity: 1 } 85% { opacity: 1 } 100% { left: 100%; opacity: 0 } }
      `}</style>
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="eyebrow">Live pipeline · {scopeLabel}</div>
          <h2 className="mt-1 font-display text-lg font-semibold tracking-tight text-ink">How each document is verified</h2>
        </div>
        <div
          className={cn(
            "flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium",
            total ? "border-accent/40 bg-accent/10 text-accent" : "border-line/15 bg-haze/[0.03] text-muted",
          )}
        >
          <span className="relative flex h-2 w-2">
            {total > 0 && <span className="absolute inset-0 rounded-full bg-accent animate-pulse-ring" />}
            <span className={cn("relative h-2 w-2 rounded-full", total ? "bg-accent" : "bg-faint")} />
          </span>
          {total ? (
            <span>
              <AnimatedNumber value={total} /> in flight
            </span>
          ) : (
            "Idle — ready for documents"
          )}
        </div>
      </div>

      {/* laid out by the panel's own width, not the viewport: the panel shares its row with the upload portal */}
      <div
        ref={ref}
        className={cn(row ? "flex items-stretch" : "grid gap-3", layout === "grid3" && "grid-cols-3", layout === "grid2" && "grid-cols-2")}
      >
        {STAGES.map((s, i) => {
          const isVerdict = s.key === "done";
          const count = isVerdict ? state.verified + state.suspicious : state.inFlight[s.key] ?? 0;
          const busy = !isVerdict && count > 0;
          const flowing = total > 0 && i > 0 && i > firstBusy && i <= Math.max(lastBusy + 1, firstBusy + 1);
          const Icon = s.icon;
          return (
            <div key={s.key} className={row ? "flex min-w-0 flex-1 items-center" : "contents"}>
              {row && i > 0 && <Connector flowing={flowing} />}
              <motion.div
                layout
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: i * 0.06, type: "spring", stiffness: 220, damping: 24 }}
                className={cn(
                  "relative h-full min-w-0 flex-1 rounded-2xl border p-3.5 transition-colors duration-500",
                  busy
                    ? "border-accent/40 bg-accent/[0.07] shadow-glow"
                    : isVerdict
                      ? "border-line/15 bg-haze/[0.035]"
                      : "border-line/10 bg-haze/[0.02]",
                )}
                title={s.detail}
              >
                <div className="flex items-center justify-between">
                  <span
                    className={cn(
                      "relative flex h-9 w-9 items-center justify-center rounded-xl border",
                      busy ? "border-accent/50 bg-accent/15 text-accent" : "border-line/15 bg-haze/[0.04] text-muted",
                      isVerdict && "text-ok",
                    )}
                  >
                    {busy && (
                      <span className="absolute -inset-1.5 rounded-[14px] border border-dashed border-accent/50 animate-orbit" aria-hidden="true" />
                    )}
                    <Icon size={17} strokeWidth={1.8} />
                  </span>
                  <span className="font-mono text-[10px] text-faint">{String(i + 1).padStart(2, "0")}</span>
                </div>
                <div className="mt-3 flex min-w-0 items-baseline gap-2">
                  <AnimatedNumber
                    value={count}
                    className={cn(
                      "font-display text-2xl font-semibold tabular-nums",
                      busy ? "text-ink" : count ? "text-ink" : "text-faint",
                    )}
                  />
                  <span className={cn("truncate text-xs font-medium", busy ? "text-accent" : "text-muted")}>{s.label}</span>
                </div>
                <p className="mt-1 line-clamp-2 text-[11px] leading-4 text-faint">{s.detail}</p>
                {isVerdict && <VerdictSplit verified={state.verified} suspicious={state.suspicious} failed={state.failed} />}
              </motion.div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

function Connector({ flowing }: { flowing: boolean }) {
  return (
    <div className="relative mx-1 flex h-full w-4 shrink-0 items-center 2xl:w-8" aria-hidden="true">
      <div className={cn("relative h-px w-full", flowing ? "bg-accent/40" : "bg-line/15")}>
        {flowing &&
          [0, 0.45, 0.9].map((d) => (
            <span
              key={d}
              className="absolute top-1/2 h-1.5 w-1.5 -translate-y-1/2 rounded-full bg-accent shadow-[0_0_8px_rgb(var(--accent))]"
              style={{ animation: `te-travel 1.35s ${d}s linear infinite` }}
            />
          ))}
        <span
          className={cn(
            "absolute -right-0.5 top-1/2 h-1.5 w-1.5 -translate-y-1/2 rotate-45 border-r border-t",
            flowing ? "border-accent/70" : "border-line/25",
          )}
        />
      </div>
    </div>
  );
}

function VerdictSplit({ verified, suspicious, failed }: { verified: number; suspicious: number; failed: number }) {
  const sum = verified + suspicious || 1;
  return (
    <div className="mt-2.5">
      <div className="flex h-1.5 overflow-hidden rounded-full bg-haze/[0.06]">
        <motion.span
          className="h-full bg-ok shadow-[0_0_8px_rgb(var(--ok))]"
          initial={false}
          animate={{ width: `${(verified / sum) * 100}%` }}
          transition={{ type: "spring", stiffness: 80, damping: 20 }}
        />
        <motion.span
          className="h-full bg-bad shadow-[0_0_8px_rgb(var(--bad))]"
          initial={false}
          animate={{ width: `${(suspicious / sum) * 100}%` }}
          transition={{ type: "spring", stiffness: 80, damping: 20 }}
        />
      </div>
      <div className="mt-1.5 flex flex-wrap gap-x-2 font-mono text-[10px]">
        <span className="text-ok">{verified} ok</span>
        <span className="text-bad">{suspicious} flagged</span>
        {failed > 0 && <span className="text-warn">{failed} failed</span>}
      </div>
    </div>
  );
}

/** Six nodes need ~130 px each in a single row; below that the pipeline wraps into a 3×2 (or 2×3) grid. */
const ROW_MIN = 6 * 130 + 5 * 24;
const GRID3_MIN = 3 * 150;

function useFlowLayout() {
  const ref = useRef<HTMLDivElement>(null);
  const [layout, setLayout] = useState<"row" | "grid3" | "grid2">("grid3");
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const measure = (w: number) => setLayout(w >= ROW_MIN ? "row" : w >= GRID3_MIN ? "grid3" : "grid2");
    measure(el.clientWidth);
    const ro = new ResizeObserver(([e]) => measure(e.contentRect.width));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return { ref, layout };
}
