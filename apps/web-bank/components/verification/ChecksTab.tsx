"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import type { BBox, CheckEvidence, CheckResult, RuleOutcome } from "@tradeeagle/api-client";
import { Badge, EmptyState, SeverityBadge, cn, fmtValue } from "@tradeeagle/ui";
import { EyeIcon, OUTCOME_COLORS, documentHref, evidenceLabel } from "./shared";

export interface ViewerJump {
  page_no: number;
  bbox: BBox | null;
}

/** Stable key for a check result (rule ids are unique per document). */
export function checkKey(r: CheckResult, index: number): string {
  return `${r.rule_id}#${index}`;
}

/** Whether a piece of evidence points at the document currently being viewed. */
export function isLocalEvidence(ev: CheckEvidence, currentId: string): boolean {
  return !ev.document_id || ev.document_id === currentId;
}

/** Evidence chip: jumps inside the viewer (same document) or links to the other document's page (and flashes there). */
export function EvidenceLink({
  ev,
  currentId,
  onJump,
}: {
  ev: CheckEvidence;
  currentId: string;
  onJump: (t: ViewerJump) => void;
}) {
  const value = ev.value === null || ev.value === undefined ? null : fmtValue(ev.value);
  const label = (
    <>
      <span className="font-medium">{evidenceLabel(ev)}</span>
      {value && (
        <>
          <span className="text-faint"> → </span>
          <span className="break-all font-mono">{value.length > 80 ? `${value.slice(0, 80)}…` : value}</span>
        </>
      )}
    </>
  );
  const cls =
    "inline-flex max-w-full items-baseline gap-0.5 rounded border px-1.5 py-0.5 text-left text-[11px] leading-4";
  if (!isLocalEvidence(ev, currentId)) {
    return (
      <Link
        href={documentHref(ev.document_id as string, ev.page_no, ev.bbox)}
        className={cn(cls, "border-accent2/30 bg-accent2/10 text-accent2 hover:bg-accent2/15")}
        title={`Open ${ev.filename ?? "the other document"}${ev.page_no ? ` at page ${ev.page_no}` : ""}`}
        onClick={(e) => e.stopPropagation()}
      >
        <span className="mr-0.5 text-accent2">↗</span>
        <span className="min-w-0">{label}</span>
      </Link>
    );
  }
  if (!ev.page_no) {
    return (
      <span className={cn(cls, "border-line/10 bg-haze/[0.03] text-ink/80")}>
        <span className="min-w-0">{label}</span>
      </span>
    );
  }
  return (
    <button
      type="button"
      className={cn(cls, "border-accent/30 bg-accent/10 text-accent hover:bg-accent/15")}
      title="Show on the page"
      onClick={(e) => {
        e.stopPropagation();
        onJump({ page_no: ev.page_no as number, bbox: ev.bbox });
      }}
    >
      <span className="min-w-0">{label}</span>
    </button>
  );
}

const GROUPS: { outcome: RuleOutcome; label: string; collapsed?: boolean }[] = [
  { outcome: "fail", label: "Failed" },
  { outcome: "warn", label: "Warnings" },
  { outcome: "manual", label: "Check manually" },
  { outcome: "pass", label: "Passed" },
  { outcome: "na", label: "Not applicable", collapsed: true },
];

const OUTCOME_GLYPH: Record<RuleOutcome, string> = { fail: "✗", warn: "!", manual: "", pass: "✓", na: "–" };

export function OutcomeGlyph({ outcome, className }: { outcome: RuleOutcome; className?: string }) {
  if (outcome === "manual") return <EyeIcon className={cn("inline", className)} />;
  return (
    <span className={cn("inline-block w-3 text-center font-bold", className)} style={{ color: OUTCOME_COLORS[outcome] }}>
      {OUTCOME_GLYPH[outcome]}
    </span>
  );
}

export function ChecksTab({
  results,
  currentId,
  selectedKey,
  onSelect,
  onJump,
}: {
  results: CheckResult[];
  currentId: string;
  selectedKey: string | null;
  onSelect: (key: string | null, r: CheckResult | null) => void;
  onJump: (t: ViewerJump) => void;
}) {
  const [open, setOpen] = useState<Record<string, boolean>>(() =>
    Object.fromEntries(GROUPS.map((g) => [g.outcome, !g.collapsed])),
  );
  const selectedRef = useRef<HTMLLIElement | null>(null);

  // Opening a group when a check from the summary box is selected.
  useEffect(() => {
    if (!selectedKey) return;
    const idx = Number(selectedKey.split("#").pop());
    const r = results[idx];
    if (r && !open[r.outcome]) setOpen((prev) => ({ ...prev, [r.outcome]: true }));
    const t = window.setTimeout(() => selectedRef.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }), 30);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedKey]);

  if (!results.length) return <EmptyState title="No checks yet" description="Checks appear once processing has finished." />;

  const indexed = results.map((r, i) => ({ r, key: checkKey(r, i) }));

  return (
    <div className="pane-scroll h-full overflow-y-auto">
      {GROUPS.map((g) => {
        const rows = indexed.filter((x) => x.r.outcome === g.outcome);
        if (!rows.length) return null;
        const isOpen = open[g.outcome];
        return (
          <section key={g.outcome} className="border-b border-line/10">
            <button
              type="button"
              onClick={() => setOpen((prev) => ({ ...prev, [g.outcome]: !isOpen }))}
              className="sticky top-0 z-[1] flex w-full items-center gap-2 bg-haze/[0.03] px-3 py-1.5 text-left text-[11px] font-semibold uppercase tracking-wide text-muted hover:bg-haze/[0.06]"
            >
              <span className="w-3 text-faint">{isOpen ? "▾" : "▸"}</span>
              <OutcomeGlyph outcome={g.outcome} />
              {g.label}
              <span className="rounded-full bg-haze/[0.08] px-1.5 text-[10px] text-ink/80">{rows.length}</span>
            </button>
            {isOpen && (
              <ul className="divide-y divide-line/[0.07]">
                {rows.map(({ r, key }) => {
                  const selected = key === selectedKey;
                  return (
                    <li
                      key={key}
                      ref={selected ? selectedRef : undefined}
                      onClick={() => onSelect(selected ? null : key, selected ? null : r)}
                      className={cn(
                        "cursor-pointer border-l-[3px] px-3 py-2 hover:bg-haze/[0.04]",
                        selected && "bg-accent/10 ring-1 ring-inset ring-accent/50",
                      )}
                      style={{ borderLeftColor: OUTCOME_COLORS[r.outcome] }}
                    >
                      <div className="flex items-start gap-1.5">
                        <OutcomeGlyph outcome={r.outcome} className="mt-0.5" />
                        <div className="min-w-0 flex-1">
                          <div className="text-xs font-semibold text-ink">{r.title}</div>
                          <div className="mt-0.5 flex flex-wrap items-center gap-1 text-[10px] text-muted">
                            <span className="font-mono">{r.rule_id}</span>
                            <SeverityBadge severity={r.severity} className="text-[9px]" />
                            <Badge tone="neutral" className="text-[10px]">
                              {r.category}
                            </Badge>
                          </div>
                        </div>
                      </div>
                      {r.message && (
                        <p className={cn("mt-1 text-xs", r.outcome === "fail" ? "text-bad" : r.outcome === "warn" ? "text-warn" : "text-ink/80")}>
                          {r.message}
                        </p>
                      )}
                      {r.refs.length > 0 && (
                        <div className="mt-1 flex flex-wrap gap-1">
                          {r.refs.map((ref) => (
                            <span key={ref} className="rounded bg-haze/[0.05] px-1 text-[10px] text-muted ring-1 ring-inset ring-line/15">
                              {ref}
                            </span>
                          ))}
                        </div>
                      )}
                      {r.evidence.length > 0 && (
                        <div className="mt-1.5 flex flex-col items-start gap-1">
                          {r.evidence.map((ev, i) => (
                            <EvidenceLink key={i} ev={ev} currentId={currentId} onJump={onJump} />
                          ))}
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        );
      })}
    </div>
  );
}
