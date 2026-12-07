"use client";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  Activity,
  Coins,
  Cpu,
  FileStack,
  Gauge,
  RefreshCw,
  Search,
  ShieldAlert,
  Timer,
  type LucideIcon,
} from "lucide-react";
import {
  errorMessage,
  type AiUsageSummary,
  type LlmCallDetail,
  type LlmCallListParams,
  type LlmUsageAgg,
} from "@tradeeagle/api-client";
import { Button, EmptyState, ErrorBanner, Input, Select, Spinner, cn, fmtDateTime, relativeTime, useAsync } from "@tradeeagle/ui";
import { useAuth } from "@/lib/auth-context";
import { PageHeader } from "@/components/AppShell";
import { AnimatedNumber } from "@/components/fx/AnimatedNumber";
import { ScoreRing } from "@/components/fx/ScoreRing";
import {
  CallDetailModal,
  ROUTE_LABEL,
  STATUS_META,
  StackedBars,
  StatusPill,
  fmtCost,
  fmtMs,
  fmtTokens,
  statusMeta,
} from "@/components/ai-usage/parts";

const POLL_MS = 10_000;
const PAGE_SIZE = 50;

const WINDOWS = [
  { days: 1, label: "24 h" },
  { days: 7, label: "7 days" },
  { days: 30, label: "30 days" },
  { days: 0, label: "All time" },
];

type StateFilter = "" | "ok" | "failed";
const STATE_FILTERS: { key: StateFilter; label: string }[] = [
  { key: "", label: "All" },
  { key: "ok", label: "Succeeded" },
  { key: "failed", label: "Failed" },
];

export default function AiUsagePage() {
  const { api } = useAuth();
  const [days, setDays] = useState(7);
  const [state, setState] = useState<StateFilter>("");
  const [route, setRoute] = useState("");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);

  useEffect(() => {
    const t = setTimeout(() => {
      setQ(search.trim());
      setOffset(0);
    }, 300);
    return () => clearTimeout(t);
  }, [search]);

  const summary = useAsync(() => api.getAiUsageSummary(days), [days]);
  const params: LlmCallListParams = useMemo(
    () => ({ days, status: state || undefined, route: route || undefined, q: q || undefined, limit: PAGE_SIZE, offset }),
    [days, state, route, q, offset],
  );
  const calls = useAsync(() => api.listLlmCalls(params), [params]);

  // live: refresh quietly while the page is open
  const reloadSummary = summary.reload;
  const reloadCalls = calls.reload;
  useEffect(() => {
    const h = setInterval(() => {
      if (document.visibilityState === "visible") {
        void reloadSummary();
        void reloadCalls();
      }
    }, POLL_MS);
    return () => clearInterval(h);
  }, [reloadSummary, reloadCalls]);

  // ---- call detail
  const [openId, setOpenId] = useState<string | null>(null);
  const [detail, setDetail] = useState<LlmCallDetail | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  useEffect(() => {
    if (!openId) return;
    const ctrl = new AbortController();
    api
      .getLlmCall(openId, ctrl.signal)
      .then(setDetail)
      .catch((e) => {
        if ((e as Error)?.name !== "AbortError") setDetailError(errorMessage(e));
      });
    return () => ctrl.abort();
  }, [api, openId]);
  const openCall = (id: string) => {
    setDetail(null);
    setDetailError(null);
    setOpenId(id);
  };
  const closeCall = () => {
    setOpenId(null);
    setDetail(null);
    setDetailError(null);
  };

  const s = summary.data;
  const t = s?.totals;
  const successRate = t && t.calls ? t.succeeded / t.calls : null;
  const items = calls.data?.items ?? [];
  const total = calls.data?.total ?? 0;
  const filtersActive = !!state || !!route || !!q;

  return (
    <div className="mx-auto max-w-[1600px] px-4 pb-12 pt-2 md:px-6">
      <PageHeader
        eyebrow="Observability"
        title={
          <>
            AI <span className="text-gradient">usage</span>
          </>
        }
        subtitle="Every LLM call the platform made — its state, tokens, cost and latency — and why failed calls failed. Each retry or fallback is its own call."
        actions={
          <>
            <div className="flex rounded-xl border border-line/10 bg-haze/[0.03] p-0.5" role="group" aria-label="Time window">
              {WINDOWS.map((w) => (
                <button
                  key={w.days}
                  type="button"
                  onClick={() => {
                    setDays(w.days);
                    setOffset(0);
                  }}
                  aria-pressed={days === w.days}
                  className={cn(
                    "relative rounded-lg px-2.5 py-1 text-xs font-medium transition-colors",
                    days === w.days ? "text-ink" : "text-muted hover:text-ink",
                  )}
                >
                  {days === w.days && (
                    <motion.span
                      layoutId="usage-window"
                      className="absolute inset-0 rounded-lg border border-accent/30 bg-accent/15"
                      transition={{ type: "spring", stiffness: 400, damping: 32 }}
                    />
                  )}
                  <span className="relative">{w.label}</span>
                </button>
              ))}
            </div>
            <Button
              size="sm"
              onClick={() => void Promise.all([summary.reload(), calls.reload()])}
              loading={summary.loading && !!summary.data}
              aria-label="Refresh"
            >
              <RefreshCw size={14} /> Refresh
            </Button>
          </>
        }
      />

      {!!summary.error && !s && <ErrorBanner error={summary.error} onRetry={() => void summary.reload()} />}
      {!s && summary.loading && (
        <div className="py-16 text-center">
          <Spinner label="Loading AI usage…" />
        </div>
      )}

      {s && t && (
        <>
          {/* ---- KPIs */}
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
            <Kpi index={0} icon={Activity} label="LLM calls" value={t.calls} sub={`${t.succeeded.toLocaleString()} ok · ${t.failed.toLocaleString()} failed`} />
            <div className="glass flex items-center gap-3 px-4 py-3.5">
              <ScoreRing score={successRate} size={52} stroke={4.5} />
              <div className="min-w-0">
                <div className="text-[11px] font-medium uppercase tracking-[0.14em] text-muted">Success rate</div>
                <div className="mt-0.5 text-[11px] text-faint">
                  {t.failed ? `${t.failed} failed attempt${t.failed === 1 ? "" : "s"}` : "no failures"}
                </div>
              </div>
            </div>
            <Kpi
              index={2}
              icon={Cpu}
              label="Tokens"
              value={t.total_tokens}
              format={fmtTokens}
              sub={`${fmtTokens(t.input_tokens)} in · ${fmtTokens(t.output_tokens)} out${t.cache_read_tokens ? ` · ${fmtTokens(t.cache_read_tokens)} cached` : ""}`}
            />
            <Kpi index={3} icon={Coins} label="Est. cost" value={t.cost_usd} format={fmtCost} sub={`provider: ${s.provider_default}`} />
            <Kpi index={4} icon={Timer} label="Avg latency" value={t.avg_latency_ms} format={fmtMs} sub={`p95 ${fmtMs(t.p95_latency_ms)}`} />
            <Kpi index={5} icon={FileStack} label="Documents" value={t.documents} sub="read with AI in this window" />
          </div>

          {/* ---- states */}
          <StatesBar summary={s} />

          {/* ---- timelines */}
          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <section className="glass p-5">
              <h2 className="font-display text-sm font-semibold text-ink">Calls over time</h2>
              <p className="mb-3 text-[11px] text-faint">per {s.window.granularity}</p>
              <StackedBars
                data={s.timeline}
                series={[
                  { key: "ok", label: "Succeeded", v: "--ok" },
                  { key: "failed", label: "Failed", v: "--bad" },
                ]}
                value={(r, k) => (k === "failed" ? r.failed : r.calls - r.failed)}
                format={(n) => Math.round(n).toLocaleString()}
                bucketLabel={(b) => bucketLabel(b, s.window.granularity)}
              />
            </section>
            <section className="glass p-5">
              <h2 className="font-display text-sm font-semibold text-ink">Tokens over time</h2>
              <p className="mb-3 text-[11px] text-faint">per {s.window.granularity}</p>
              <StackedBars
                data={s.timeline}
                series={[
                  { key: "in", label: "Input tokens", v: "--chart-1" },
                  { key: "out", label: "Output tokens", v: "--chart-2" },
                ]}
                value={(r, k) => (k === "in" ? r.input_tokens : r.output_tokens)}
                format={fmtTokens}
                bucketLabel={(b) => bucketLabel(b, s.window.granularity)}
              />
            </section>
          </div>

          {/* ---- breakdowns + failures */}
          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <div className="flex min-w-0 flex-col gap-4">
              <Breakdown
                title="By pipeline step"
                rows={s.by_route.map((r) => ({ key: r.route, name: ROUTE_LABEL[r.route] ?? r.route, sub: r.route, ...r }))}
                onPick={(key) => {
                  setRoute(key);
                  setOffset(0);
                }}
              />
              <Breakdown
                title="By model"
                rows={s.by_model.map((m) => ({ key: `${m.provider}:${m.model}`, name: m.model, sub: m.provider, ...m }))}
              />
            </div>
            <FailureReasons summary={s} onOpen={openCall} />
          </div>
        </>
      )}

      {/* ---- call log */}
      <section className="glass mt-4 min-w-0 overflow-hidden">
        <div className="flex flex-wrap items-center gap-2 border-b border-line/10 px-4 py-3">
          <h2 className="mr-2 font-display text-sm font-semibold text-ink">Call log</h2>
          <div className="flex rounded-xl border border-line/10 bg-haze/[0.03] p-0.5">
            {STATE_FILTERS.map((f) => (
              <button
                key={f.key || "all"}
                type="button"
                onClick={() => {
                  setState(f.key);
                  setOffset(0);
                }}
                className={cn(
                  "relative rounded-lg px-2.5 py-1 text-xs font-medium transition-colors",
                  state === f.key ? "text-ink" : "text-muted hover:text-ink",
                )}
              >
                {state === f.key && (
                  <motion.span
                    layoutId="log-filter"
                    className="absolute inset-0 rounded-lg border border-accent/30 bg-accent/15"
                    transition={{ type: "spring", stiffness: 400, damping: 32 }}
                  />
                )}
                <span className="relative">{f.label}</span>
              </button>
            ))}
          </div>
          <div className="w-44">
            <Select
              value={route}
              onChange={(e) => {
                setRoute(e.target.value);
                setOffset(0);
              }}
              className="h-8 text-xs"
              aria-label="Pipeline step"
            >
              <option value="">All steps</option>
              {Object.entries(ROUTE_LABEL).map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </Select>
          </div>
          <div className="relative w-64">
            <Search size={13} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-faint" />
            <Input
              placeholder="Error text, model, prompt, file…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="h-8 pl-8 text-xs"
              aria-label="Search calls"
            />
          </div>
          <span className="ml-auto flex items-center gap-2 font-mono text-[11px] text-muted">
            <span className="relative flex h-1.5 w-1.5">
              <span className="absolute inset-0 rounded-full bg-accent animate-pulse-ring" />
              <span className="relative h-1.5 w-1.5 rounded-full bg-accent" />
            </span>
            live · {total} call{total === 1 ? "" : "s"}
          </span>
        </div>

        {!!calls.error && (
          <div className="p-3">
            <ErrorBanner error={calls.error} onRetry={() => void calls.reload()} />
          </div>
        )}

        <div className="overflow-x-auto">
          <table className="w-full min-w-[980px] text-xs">
            <thead>
              <tr className="border-b border-line/10 text-left text-[10px] font-medium uppercase tracking-[0.14em] text-faint">
                <th className="px-4 py-2 font-medium">When</th>
                <th className="px-2 py-2 font-medium">State</th>
                <th className="px-2 py-2 font-medium">Step · model</th>
                <th className="px-2 py-2 font-medium">Document</th>
                <th className="px-2 py-2 text-right font-medium">Tokens in / out</th>
                <th className="px-2 py-2 text-right font-medium">Cost</th>
                <th className="px-2 py-2 text-right font-medium">Latency</th>
                <th className="px-4 py-2 font-medium">Failure reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line/[0.07]">
              <AnimatePresence initial={false}>
                {items.map((c, i) => (
                  <motion.tr
                    key={c.id}
                    layout="position"
                    initial={{ opacity: 0, y: 6 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0 }}
                    transition={{ delay: Math.min(i, 15) * 0.015 }}
                    onClick={() => openCall(c.id)}
                    className={cn("cursor-pointer transition-colors hover:bg-haze/[0.04]", !c.ok && "bg-bad/[0.04]")}
                  >
                    <td className="whitespace-nowrap px-4 py-2.5 text-muted" title={fmtDateTime(c.created_at)}>
                      {relativeTime(c.created_at)}
                    </td>
                    <td className="px-2 py-2.5">
                      <StatusPill status={c.status} />
                    </td>
                    <td className="max-w-[220px] px-2 py-2.5">
                      <div className="truncate text-ink">{ROUTE_LABEL[c.route] ?? c.route}</div>
                      <div className="truncate font-mono text-[10px] text-faint" title={`${c.provider}:${c.model} · ${c.prompt_id} v${c.prompt_version}`}>
                        {c.provider}:{c.model}
                      </div>
                    </td>
                    <td className="max-w-[240px] px-2 py-2.5">
                      {c.document ? (
                        <Link
                          href={`/dashboard/documents/${c.document.id}`}
                          onClick={(e) => e.stopPropagation()}
                          className="block truncate text-ink hover:text-accent"
                          title={`${c.document.filename} · ${c.document.pack_name}`}
                        >
                          {c.document.doc_type === "other" ? c.document.filename : c.document.doc_type_label}
                          <span className="block truncate text-[10px] text-faint">{c.document.filename}</span>
                        </Link>
                      ) : (
                        <span className="text-faint" title="Calls made before documents were linked, or for a deleted document">
                          —
                        </span>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-2 py-2.5 text-right font-mono text-ink/90">
                      {fmtTokens(c.input_tokens)} <span className="text-faint">/</span> {fmtTokens(c.output_tokens)}
                    </td>
                    <td className="whitespace-nowrap px-2 py-2.5 text-right font-mono text-muted">{fmtCost(c.cost_usd)}</td>
                    <td className="whitespace-nowrap px-2 py-2.5 text-right font-mono text-muted">{fmtMs(c.latency_ms)}</td>
                    <td className="max-w-[340px] px-4 py-2.5">
                      {c.failure_reason ? (
                        <span className="line-clamp-2 text-bad/90" title={c.error ?? undefined}>
                          {c.failure_reason}
                        </span>
                      ) : (
                        <span className="text-faint">—</span>
                      )}
                    </td>
                  </motion.tr>
                ))}
              </AnimatePresence>
            </tbody>
          </table>
        </div>

        {calls.loading && !calls.data && (
          <div className="p-8 text-center">
            <Spinner label="Loading calls…" />
          </div>
        )}
        {!calls.loading && !calls.error && items.length === 0 && (
          <EmptyState
            title={filtersActive ? "No calls match these filters" : "No LLM calls in this window"}
            description={
              filtersActive
                ? "Clear the state, step or search to see more calls."
                : "Calls appear here as soon as documents are read. Pages with an unambiguous title are classified without the AI."
            }
            action={
              filtersActive ? (
                <Button
                  size="xs"
                  onClick={() => {
                    setState("");
                    setRoute("");
                    setSearch("");
                    setQ("");
                    setOffset(0);
                  }}
                >
                  Clear filters
                </Button>
              ) : undefined
            }
          />
        )}
        {total > PAGE_SIZE && (
          <div className="flex items-center justify-between border-t border-line/10 px-4 py-2.5 text-xs text-muted">
            <span className="font-mono">
              {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total}
            </span>
            <div className="flex gap-1">
              <Button size="xs" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>
                Previous
              </Button>
              <Button size="xs" disabled={offset + PAGE_SIZE >= total} onClick={() => setOffset(offset + PAGE_SIZE)}>
                Next
              </Button>
            </div>
          </div>
        )}
      </section>

      <CallDetailModal call={detail} loading={!!openId && !detail && !detailError} error={detailError} onClose={closeCall} />
    </div>
  );
}

/* ------------------------------------------------------------------------------------------------ */

function bucketLabel(b: string, g: "hour" | "day"): string {
  // buckets are UTC ("2026-12-03" or "2026-12-03T09:00:00")
  const d = new Date(g === "hour" ? `${b}Z` : `${b}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return b;
  return g === "hour"
    ? d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

function Kpi({
  icon: Icon,
  label,
  value,
  sub,
  format,
  index,
}: {
  icon: LucideIcon;
  label: string;
  value: number;
  sub?: string;
  format?: (n: number) => string;
  index: number;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: 0.04 * index, type: "spring", stiffness: 240, damping: 24 }}
      className="glass relative overflow-hidden px-4 py-3.5"
    >
      <div className="flex items-center justify-between">
        <span className="text-[11px] font-medium uppercase tracking-[0.14em] text-muted">{label}</span>
        <Icon size={15} strokeWidth={1.8} className="text-accent" />
      </div>
      <div className="mt-2 font-display text-2xl font-semibold tabular-nums text-ink">
        <AnimatedNumber value={value} format={format} />
      </div>
      <div className="mt-0.5 truncate text-[11px] text-faint" title={sub}>
        {sub ?? ""}
      </div>
    </motion.div>
  );
}

/** Share of calls in each state, as one segmented bar with a labelled legend explaining every state. */
function StatesBar({ summary: s }: { summary: AiUsageSummary }) {
  const total = s.totals.calls || 1;
  const order = Object.keys(STATUS_META);
  const rows = [...s.by_status].sort((a, b) => order.indexOf(a.status) - order.indexOf(b.status));
  return (
    <section className="glass mt-4 p-5">
      <div className="mb-3 flex items-center gap-2">
        <Gauge size={15} className="text-accent" />
        <h2 className="font-display text-sm font-semibold text-ink">Call states</h2>
        <span className="text-[11px] text-faint">share of all attempts in the window</span>
      </div>
      <div className="flex h-2.5 overflow-hidden rounded-full bg-haze/[0.06]">
        {rows.map((r, i) => (
          <motion.span
            key={r.status}
            initial={{ width: 0 }}
            animate={{ width: `${(r.calls / total) * 100}%` }}
            transition={{ type: "spring", stiffness: 90, damping: 20, delay: i * 0.05 }}
            className={cn("h-full", i > 0 && "border-l-2 border-panel")}
            style={{ background: `rgb(var(${statusMeta(r.status).v}))` }}
            title={`${statusMeta(r.status).label}: ${r.calls}`}
          />
        ))}
      </div>
      <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-5">
        {order.map((key) => {
          const m = statusMeta(key);
          const n = s.by_status.find((x) => x.status === key)?.calls ?? 0;
          const Icon = m.icon;
          return (
            <div key={key} className={cn("rounded-xl border border-line/10 px-3 py-2.5", !n && "opacity-55")}>
              <div className="flex items-center gap-1.5 text-xs font-medium" style={{ color: `rgb(var(${m.v}))` }}>
                <Icon size={13} strokeWidth={2} /> {m.label}
                <span className="ml-auto font-mono text-ink">{n.toLocaleString()}</span>
              </div>
              <p className="mt-1 text-[11px] leading-4 text-faint">{m.meaning}</p>
            </div>
          );
        })}
      </div>
    </section>
  );
}

function Breakdown({
  title,
  rows,
  onPick,
}: {
  title: string;
  rows: (LlmUsageAgg & { key: string; name: string; sub: string })[];
  onPick?: (key: string) => void;
}) {
  const maxTokens = Math.max(1, ...rows.map((r) => r.input_tokens + r.output_tokens));
  return (
    <section className="glass p-5">
      <h2 className="mb-3 font-display text-sm font-semibold text-ink">{title}</h2>
      {rows.length === 0 ? (
        <p className="text-xs text-faint">No calls in this window.</p>
      ) : (
        <div className="space-y-3">
          {rows.map((r) => {
            const tokens = r.input_tokens + r.output_tokens;
            const Row = onPick ? "button" : "div";
            return (
              <Row
                key={r.key}
                {...(onPick ? { type: "button" as const, onClick: () => onPick(r.key), title: "Show these calls in the log" } : {})}
                className={cn("block w-full rounded-xl px-2 py-1.5 text-left", onPick && "transition-colors hover:bg-haze/[0.04]")}
              >
                <div className="flex items-baseline gap-2 text-xs">
                  <span className="truncate font-medium text-ink">{r.name}</span>
                  <span className="truncate font-mono text-[10px] text-faint">{r.sub}</span>
                  <span className="ml-auto whitespace-nowrap font-mono text-[11px] text-muted">
                    {r.calls} call{r.calls === 1 ? "" : "s"}
                    {r.failed > 0 && <span className="text-bad"> · {r.failed} failed</span>}
                  </span>
                </div>
                {/* tokens: input + output share of the busiest row */}
                <div className="mt-1.5 flex h-1.5 overflow-hidden rounded-full bg-haze/[0.06]" title={`${tokens.toLocaleString()} tokens`}>
                  <span className="h-full bg-chart-1" style={{ width: `${(r.input_tokens / maxTokens) * 100}%` }} />
                  <span className="h-full border-l-2 border-panel bg-chart-2" style={{ width: `${(r.output_tokens / maxTokens) * 100}%` }} />
                </div>
                <div className="mt-1 flex gap-3 font-mono text-[10px] text-faint">
                  <span>{fmtTokens(r.input_tokens)} in</span>
                  <span>{fmtTokens(r.output_tokens)} out</span>
                  <span>{fmtCost(r.cost_usd)}</span>
                  <span className="ml-auto">avg {fmtMs(r.avg_latency_ms)}</span>
                </div>
              </Row>
            );
          })}
        </div>
      )}
    </section>
  );
}

function FailureReasons({ summary: s, onOpen }: { summary: AiUsageSummary; onOpen: (id: string) => void }) {
  return (
    <section className="glass flex min-h-0 flex-col p-5">
      <div className="mb-3 flex items-center gap-2">
        <ShieldAlert size={15} className="text-bad" />
        <h2 className="font-display text-sm font-semibold text-ink">Reasons of failure</h2>
        <span className="ml-auto font-mono text-[11px] text-faint">{s.totals.failed} failed</span>
      </div>
      {s.failure_reasons.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-2 py-8 text-center">
          <span className="flex h-10 w-10 items-center justify-center rounded-2xl border border-ok/30 bg-ok/10 text-ok">
            <Gauge size={18} />
          </span>
          <p className="text-sm text-ink">No failed calls in this window</p>
          <p className="max-w-xs text-xs text-faint">Failed attempts are grouped here by their error, with the step and model involved.</p>
        </div>
      ) : (
        <ul className="pane-scroll -mx-1 max-h-[460px] space-y-2 overflow-y-auto px-1">
          {s.failure_reasons.map((r) => (
            <li key={`${r.status}:${r.reason}`}>
              <button
                type="button"
                onClick={() => onOpen(r.example_call_id)}
                className="w-full rounded-xl border border-line/10 bg-haze/[0.02] px-3 py-2.5 text-left transition-colors hover:border-bad/35 hover:bg-bad/[0.05]"
                title="Open the latest call with this error"
              >
                <div className="flex items-center gap-2">
                  <StatusPill status={r.status} />
                  <span className="font-mono text-[11px] text-ink">× {r.calls}</span>
                  <span className="ml-auto text-[10px] text-faint">last {relativeTime(r.last_at)}</span>
                </div>
                <p className="mt-1.5 break-words text-xs text-ink/90">{r.reason}</p>
                <div className="mt-1 flex flex-wrap gap-1">
                  {r.routes.map((x) => (
                    <span key={x} className="rounded-full border border-line/15 px-1.5 text-[10px] text-muted">
                      {ROUTE_LABEL[x] ?? x}
                    </span>
                  ))}
                  {r.models.map((x) => (
                    <span key={x} className="rounded-full border border-line/15 px-1.5 font-mono text-[10px] text-faint">
                      {x}
                    </span>
                  ))}
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
