"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Activity } from "lucide-react";
import type { VerificationDocSummary, VerificationStage, VerificationStatus } from "@tradeeagle/api-client";
import { cn } from "@tradeeagle/ui";
import { docStage, stageMeta } from "@/lib/stages";

export interface ActivityEvent {
  key: string;
  docId: string;
  filename: string;
  docType: string;
  stage: VerificationStage;
  status: VerificationStatus;
  at: number;
}

const MAX_EVENTS = 40;

function toEvent(d: VerificationDocSummary, at: number): ActivityEvent {
  return {
    key: `${d.id}:${d.status}:${docStage(d)}:${at}`,
    docId: d.id,
    filename: d.filename,
    docType: d.doc_type === "other" && (d.status === "queued" || d.status === "processing") ? "" : d.doc_type_label,
    stage: docStage(d),
    status: d.status,
    at,
  };
}

/**
 * Turns successive polls of the document list into a stream of step changes
 * ("Bill of lading → extracting"). Seeded with the most recently finished documents.
 */
export function useActivityStream(docs: VerificationDocSummary[]): ActivityEvent[] {
  const prev = useRef<Map<string, string> | null>(null);
  const [events, setEvents] = useState<ActivityEvent[]>([]);

  useEffect(() => {
    const now = Date.now();
    const sig = (d: VerificationDocSummary) => `${d.status}:${docStage(d)}`;
    if (prev.current === null) {
      if (!docs.length) return;
      prev.current = new Map(docs.map((d) => [d.id, sig(d)]));
      const seeded = [...docs]
        .filter((d) => d.verified_at || d.stage_at)
        .sort((a, b) => Date.parse(b.verified_at ?? b.stage_at ?? "") - Date.parse(a.verified_at ?? a.stage_at ?? ""))
        .slice(0, 6)
        .map((d) => toEvent(d, Date.parse(d.verified_at ?? d.stage_at ?? "") || now));
      setEvents(seeded);
      return;
    }
    const changed: ActivityEvent[] = [];
    for (const d of docs) {
      const before = prev.current.get(d.id);
      if (before !== sig(d)) changed.push(toEvent(d, now));
      prev.current.set(d.id, sig(d));
    }
    if (changed.length) setEvents((e) => [...changed, ...e].slice(0, MAX_EVENTS));
  }, [docs]);

  return events;
}

function ago(at: number, now: number): string {
  const s = Math.max(0, Math.round((now - at) / 1000));
  if (s < 5) return "now";
  if (s < 60) return `${s}s`;
  const m = Math.round(s / 60);
  if (m < 60) return `${m}m`;
  const h = Math.round(m / 60);
  return h < 48 ? `${h}h` : `${Math.round(h / 24)}d`;
}

export function LiveActivity({ events, className }: { events: ActivityEvent[]; className?: string }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const h = setInterval(() => setNow(Date.now()), 5000);
    return () => clearInterval(h);
  }, []);
  return (
    <section className={cn("glass flex min-h-0 flex-col", className)}>
      <header className="flex items-center gap-2 border-b border-line/10 px-5 py-3.5">
        <Activity size={15} className="text-accent" />
        <h3 className="font-display text-sm font-semibold text-ink">Live activity</h3>
        <span className="ml-auto eyebrow">step stream</span>
      </header>
      <div className="pane-scroll min-h-0 flex-1 overflow-y-auto px-3 py-2">
        {events.length === 0 ? (
          <p className="px-2 py-8 text-center text-xs text-faint">Steps appear here as documents move through the pipeline.</p>
        ) : (
          <ul className="relative">
            <span className="absolute bottom-2 left-[15px] top-2 w-px bg-line/10" aria-hidden="true" />
            <AnimatePresence initial={false}>
              {events.map((e) => {
                const m = stageMeta(e.stage);
                const Icon = m.icon;
                const tone =
                  e.status === "verified" ? "ok" : e.status === "suspicious" || e.status === "failed" ? "bad" : "accent";
                const verb =
                  e.status === "verified"
                    ? "verified"
                    : e.status === "suspicious"
                      ? "flagged suspicious"
                      : e.status === "failed"
                        ? `failed at ${m.label.toLowerCase()}`
                        : m.label.toLowerCase();
                return (
                  <motion.li
                    key={e.key}
                    layout
                    initial={{ opacity: 0, x: -14, height: 0 }}
                    animate={{ opacity: 1, x: 0, height: "auto" }}
                    exit={{ opacity: 0, height: 0 }}
                    transition={{ type: "spring", stiffness: 260, damping: 26 }}
                  >
                    <Link
                      href={`/dashboard/documents/${e.docId}`}
                      className="group relative flex items-start gap-3 rounded-xl px-1 py-2 transition-colors hover:bg-haze/[0.04]"
                    >
                      <span
                        className="relative z-[1] mt-0.5 flex h-[22px] w-[22px] shrink-0 items-center justify-center rounded-lg border"
                        style={{
                          borderColor: `rgb(var(--${tone}) / 0.45)`,
                          background: `rgb(var(--${tone}) / 0.12)`,
                          color: `rgb(var(--${tone}))`,
                        }}
                      >
                        <Icon size={12} strokeWidth={2} />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-xs font-medium text-ink group-hover:text-accent">
                          {e.docType || e.filename}
                        </span>
                        <span className="block truncate text-[11px] text-muted">
                          <span style={{ color: `rgb(var(--${tone}))` }}>{verb}</span>
                          {e.docType && <span className="text-faint"> · {e.filename}</span>}
                        </span>
                      </span>
                      <span className="shrink-0 font-mono text-[10px] text-faint">{ago(e.at, now)}</span>
                    </Link>
                  </motion.li>
                );
              })}
            </AnimatePresence>
          </ul>
        )}
      </div>
    </section>
  );
}
