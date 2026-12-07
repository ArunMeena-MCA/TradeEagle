"use client";
import Link from "next/link";
import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  BadgeCheck,
  Ban,
  Braces,
  Check,
  CircleX,
  Copy,
  FileText,
  Route as RouteIcon,
  ServerCrash,
  Shuffle,
  type LucideIcon,
} from "lucide-react";
import type { LlmCallDetail, LlmCallStatus } from "@tradeeagle/api-client";
import { ErrorBanner, Modal, Spinner, cn, fmtDateTime } from "@tradeeagle/ui";

// ------------------------------------------------------------------ status

export interface StatusMeta {
  label: string;
  /** CSS colour token (without rgb()) for the dot, pill and bar segment. */
  v: string;
  icon: LucideIcon;
  /** What this state means, in the examiner's words. */
  meaning: string;
}

export const STATUS_META: Record<LlmCallStatus, StatusMeta> = {
  ok: { label: "Succeeded", v: "--ok", icon: BadgeCheck, meaning: "Valid JSON that matched the schema on this attempt." },
  fallback_ok: {
    label: "Fallback OK",
    v: "--accent-2",
    icon: Shuffle,
    meaning: "Primary model failed; a configured fallback model answered correctly.",
  },
  schema_error: {
    label: "Invalid output",
    v: "--warn",
    icon: Braces,
    meaning: "The model answered, but not with JSON matching the schema. A repair retry follows automatically.",
  },
  provider_error: {
    label: "Provider error",
    v: "--bad",
    icon: ServerCrash,
    meaning: "The AI provider's API failed: quota / rate limit, timeout, authentication or outage.",
  },
  refused: { label: "Refused", v: "--bad", icon: Ban, meaning: "The model declined to answer (safety refusal)." },
};

export function statusMeta(s: string): StatusMeta {
  return STATUS_META[s as LlmCallStatus] ?? { label: s, v: "--faint", icon: CircleX, meaning: "Unknown state." };
}

export function StatusPill({ status, className }: { status: string; className?: string }) {
  const m = statusMeta(status);
  const Icon = m.icon;
  return (
    <span
      className={cn("inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-[11px] font-medium", className)}
      style={{ borderColor: `rgb(var(${m.v}) / 0.4)`, background: `rgb(var(${m.v}) / 0.12)`, color: `rgb(var(${m.v}))` }}
      title={m.meaning}
    >
      <Icon size={11} strokeWidth={2.2} />
      {m.label}
    </span>
  );
}

export const ROUTE_LABEL: Record<string, string> = {
  classification: "Classify pages",
  extraction: "Extract fields",
};

// ------------------------------------------------------------------ formatting

export function fmtTokens(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(n >= 10_000_000 ? 0 : 1)}M`;
  if (n >= 10_000) return `${Math.round(n / 1000)}k`;
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`;
  return String(Math.round(n));
}

export function fmtCost(n: number): string {
  if (n === 0) return "$0.00";
  if (n < 0.01) return `$${n.toFixed(4)}`;
  return `$${n.toFixed(2)}`;
}

export function fmtMs(n: number): string {
  if (n >= 10_000) return `${(n / 1000).toFixed(0)} s`;
  if (n >= 1000) return `${(n / 1000).toFixed(1)} s`;
  return `${Math.round(n)} ms`;
}

// ------------------------------------------------------------------ stacked bar chart

export interface StackSeries {
  key: string;
  label: string;
  /** CSS colour token, e.g. "--chart-1" */
  v: string;
}

/**
 * Small stacked column chart (one axis, baseline-anchored rounded tops, 2px surface gaps) with a per-column
 * hover tooltip. Legend above; values live in the tooltip and in the tables below, not on every bar.
 */
export function StackedBars<T extends { bucket: string }>({
  data,
  series,
  value,
  format,
  bucketLabel,
  height = 132,
  empty = "No calls in this window.",
}: {
  data: T[];
  series: StackSeries[];
  value: (row: T, key: string) => number;
  format: (n: number) => string;
  bucketLabel: (bucket: string) => string;
  height?: number;
  empty?: string;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const totals = data.map((d) => series.reduce((n, s) => n + value(d, s.key), 0));
  const max = Math.max(1, ...totals);
  const step = data.length > 16 ? Math.ceil(data.length / 8) : data.length > 8 ? 2 : 1;

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-muted">
        {series.map((s) => (
          <span key={s.key} className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-sm" style={{ background: `rgb(var(${s.v}))` }} />
            {s.label}
          </span>
        ))}
        <span className="ml-auto font-mono text-faint">max {format(max)}</span>
      </div>
      {data.length === 0 ? (
        <div className="flex items-center justify-center text-xs text-faint" style={{ height }}>
          {empty}
        </div>
      ) : (
        <div className="relative" onMouseLeave={() => setHover(null)}>
          {/* recessive grid: baseline + half line */}
          <div className="pointer-events-none absolute inset-x-0 border-t border-dashed border-line/10" style={{ top: height / 2 }} />
          <div className="pointer-events-none absolute inset-x-0 border-t border-line/20" style={{ top: height }} />
          <div className="flex items-end gap-[3px]" style={{ height }}>
            {data.map((d, i) => (
              <button
                key={d.bucket}
                type="button"
                onMouseEnter={() => setHover(i)}
                onFocus={() => setHover(i)}
                onBlur={() => setHover(null)}
                aria-label={`${bucketLabel(d.bucket)}: ${series.map((s) => `${s.label} ${format(value(d, s.key))}`).join(", ")}`}
                className="group flex h-full min-w-0 flex-1 flex-col-reverse items-stretch outline-none"
              >
                {series.map((s, si) => {
                  const v = value(d, s.key);
                  if (!v) return null;
                  const isTop = series.slice(si + 1).every((x) => !value(d, x.key));
                  return (
                    <motion.span
                      key={s.key}
                      initial={{ height: 0 }}
                      animate={{ height: `${(v / max) * 100}%` }}
                      transition={{ type: "spring", stiffness: 140, damping: 22, delay: Math.min(i, 30) * 0.012 }}
                      className={cn(
                        "block min-h-[2px] transition-opacity",
                        isTop && "rounded-t-[4px]",
                        si > 0 && "border-b-2 border-panel",
                        hover !== null && hover !== i && "opacity-45",
                      )}
                      style={{ background: `rgb(var(${s.v}))` }}
                    />
                  );
                })}
              </button>
            ))}
          </div>
          <div className="mt-1.5 flex gap-[3px] font-mono text-[9px] text-faint">
            {data.map((d, i) => (
              <span key={d.bucket} className="min-w-0 flex-1 truncate text-center">
                {i % step === 0 ? bucketLabel(d.bucket) : ""}
              </span>
            ))}
          </div>
          <AnimatePresence>
            {hover !== null && data[hover] && (
              <motion.div
                key="tip"
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.12 }}
                className="pointer-events-none absolute -top-2 z-10 min-w-[150px] -translate-x-1/2 -translate-y-full rounded-xl border border-line/15 bg-panel/95 px-3 py-2 text-[11px] shadow-lift backdrop-blur"
                style={{ left: `${((hover + 0.5) / data.length) * 100}%` }}
              >
                <div className="mb-1 font-medium text-ink">{bucketLabel(data[hover].bucket)}</div>
                {series.map((s) => (
                  <div key={s.key} className="flex items-center justify-between gap-4 text-muted">
                    <span className="flex items-center gap-1.5">
                      <span className="h-2 w-2 rounded-sm" style={{ background: `rgb(var(${s.v}))` }} />
                      {s.label}
                    </span>
                    <span className="font-mono text-ink">{format(value(data[hover], s.key))}</span>
                  </div>
                ))}
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ call detail

export function CallDetailModal({
  call,
  loading,
  error,
  onClose,
}: {
  call: LlmCallDetail | null;
  loading: boolean;
  error: unknown;
  onClose: () => void;
}) {
  const open = loading || !!call || !!error;
  return (
    <Modal open={open} onClose={onClose} title="LLM call" width="max-w-4xl">
      {loading && !call && (
        <div className="py-10 text-center">
          <Spinner label="Loading call…" />
        </div>
      )}
      {!!error && <ErrorBanner error={error} />}
      {call && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <StatusPill status={call.status} />
            <span className="font-mono text-[11px] text-faint">{call.id}</span>
            <span className="ml-auto text-xs text-muted">{fmtDateTime(call.created_at)}</span>
          </div>
          {!call.ok && (
            <div className="rounded-xl border border-bad/30 bg-bad/10 px-3 py-2.5 text-xs">
              <div className="mb-1 font-semibold text-bad">Why it failed</div>
              <div className="text-ink/90">{statusMeta(call.status).meaning}</div>
              {call.error && <pre className="mt-2 whitespace-pre-wrap break-words font-mono text-[11px] text-ink/80">{call.error}</pre>}
            </div>
          )}
          <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-xs sm:grid-cols-4">
            <Meta label="Step" value={ROUTE_LABEL[call.route] ?? call.route} icon={RouteIcon} />
            <Meta label="Model" value={`${call.provider}:${call.model}`} mono />
            <Meta label="Prompt" value={`${call.prompt_id} v${call.prompt_version}`} mono />
            <Meta label="Latency" value={fmtMs(call.latency_ms)} mono />
            <Meta label="Input tokens" value={call.input_tokens.toLocaleString()} mono />
            <Meta label="Output tokens" value={call.output_tokens.toLocaleString()} mono />
            <Meta label="Cache read" value={call.cache_read_tokens.toLocaleString()} mono />
            <Meta label="Est. cost" value={fmtCost(call.cost_usd)} mono />
          </dl>
          {call.document && (
            <Link
              href={`/dashboard/documents/${call.document.id}`}
              className="flex items-center gap-2 rounded-xl border border-line/10 bg-haze/[0.03] px-3 py-2 text-xs transition-colors hover:border-accent/40"
            >
              <FileText size={14} className="text-accent" />
              <span className="font-medium text-ink">{call.document.doc_type_label}</span>
              <span className="truncate text-muted">{call.document.filename}</span>
              <span className="ml-auto truncate text-faint">{call.document.pack_name}</span>
            </Link>
          )}
          {Object.keys(call.redaction_summary).length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-muted">
              <span>Redacted before sending:</span>
              {Object.entries(call.redaction_summary).map(([k, n]) => (
                <span key={k} className="rounded-full border border-line/15 px-2 py-px font-mono">
                  {k} × {n}
                </span>
              ))}
            </div>
          )}
          {call.payload_error && <div className="text-xs text-warn">{call.payload_error}</div>}
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            <Payload title="Request (redacted prompt)" text={call.request} />
            <Payload title="Response (as returned)" text={call.response} emptyText={call.ok ? "—" : "No response body — the call failed before the model answered."} />
          </div>
        </div>
      )}
    </Modal>
  );
}

function Meta({ label, value, mono, icon: Icon }: { label: string; value: string; mono?: boolean; icon?: LucideIcon }) {
  return (
    <div className="min-w-0">
      <dt className="eyebrow">{label}</dt>
      <dd className={cn("mt-0.5 flex items-center gap-1 truncate text-ink", mono && "font-mono text-[11px]")} title={value}>
        {Icon && <Icon size={12} className="text-faint" />}
        {value}
      </dd>
    </div>
  );
}

function Payload({ title, text, emptyText = "—" }: { title: string; text: string | null; emptyText?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="flex min-w-0 flex-col rounded-xl border border-line/10 bg-void/40">
      <div className="flex items-center justify-between border-b border-line/10 px-3 py-1.5">
        <span className="eyebrow">{title}</span>
        {text && (
          <button
            type="button"
            onClick={() => {
              void navigator.clipboard?.writeText(text).then(() => {
                setCopied(true);
                setTimeout(() => setCopied(false), 1200);
              });
            }}
            className="flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] text-muted transition-colors hover:bg-haze/[0.06] hover:text-ink"
          >
            {copied ? <Check size={11} /> : <Copy size={11} />} {copied ? "Copied" : "Copy"}
          </button>
        )}
      </div>
      <pre className="pane-scroll max-h-80 min-h-[80px] overflow-auto whitespace-pre-wrap break-words p-3 font-mono text-[11px] leading-5 text-ink/85">
        {text || <span className="text-faint">{emptyText}</span>}
      </pre>
    </div>
  );
}
