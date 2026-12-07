"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  BookOpen,
  CircleX,
  FileStack,
  Info,
  Loader2,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldCheck,
  ShieldExclamationPoint,
  type LucideIcon,
} from "lucide-react";
import {
  errorMessage,
  type VerificationDocListParams,
  type VerificationDocSummary,
  type VerificationPack,
  type VerificationPackCounts,
  type VerificationStatus,
  type VerificationUploadResponse,
} from "@tradeeagle/api-client";
import { Button, EmptyState, ErrorBanner, Input, Select, Spinner, cn, fmtMoney, fmtPct, relativeTime, useAsync } from "@tradeeagle/ui";
import { useAuth } from "@/lib/auth-context";
import { docStage } from "@/lib/stages";
import { PageHeader } from "@/components/AppShell";
import { AnimatedNumber } from "@/components/fx/AnimatedNumber";
import { LiveActivity, useActivityStream } from "@/components/fx/LiveActivity";
import { PipelineFlow, type PipelineState } from "@/components/fx/PipelineFlow";
import { ScoreRing } from "@/components/fx/ScoreRing";
import { StageTrack } from "@/components/fx/StageTrack";
import { UploadCard } from "@/components/verification/UploadCard";
import {
  CheckCounts,
  VerificationTag,
  isInProgress,
  isPartOfFile,
  keyFieldsLine,
  pageRangeLabel,
} from "@/components/verification/shared";

const PAGE_SIZE = 100;
const POLL_MS = 3000;

type StatusFilter = "all" | "verified" | "suspicious" | "in_progress" | "failed";
const STATUS_FILTERS: { key: StatusFilter; label: string; statuses: VerificationStatus[] | "" }[] = [
  { key: "all", label: "All", statuses: "" },
  { key: "verified", label: "Verified", statuses: ["verified"] },
  { key: "suspicious", label: "Suspicious", statuses: ["suspicious"] },
  { key: "in_progress", label: "In progress", statuses: ["queued", "processing"] },
  { key: "failed", label: "Failed", statuses: ["failed"] },
];

const EMPTY_COUNTS: VerificationPackCounts = { documents: 0, verified: 0, suspicious: 0, processing: 0, failed: 0 };

export default function DashboardPage() {
  const { api } = useAuth();

  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [packId, setPackId] = useState("");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const [kick, setKick] = useState(0); // forces polling right after an upload
  const [reverifying, setReverifying] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    const t = setTimeout(() => {
      setQ(search.trim());
      setOffset(0);
    }, 300);
    return () => clearTimeout(t);
  }, [search]);

  const packs = useAsync(() => api.listVerificationPacks(), []);
  const params: VerificationDocListParams = useMemo(
    () => ({
      status: STATUS_FILTERS.find((s) => s.key === statusFilter)?.statuses ?? "",
      pack_id: packId || undefined,
      q: q || undefined,
      limit: PAGE_SIZE,
      offset,
    }),
    [statusFilter, packId, q, offset],
  );
  const list = useAsync(() => api.listVerificationDocuments(params), [params]);
  // documents still in the pipeline (independent of the table filters) — drives the live pipeline view
  const flight = useAsync(
    () => api.listVerificationDocuments({ status: ["queued", "processing"], pack_id: packId || undefined, limit: 200 }),
    [packId],
  );

  const items = useMemo(() => list.data?.items ?? [], [list.data]);
  const inFlightDocs = useMemo(() => flight.data?.items ?? [], [flight.data]);
  const total = list.data?.total ?? 0;
  const packList = useMemo(() => packs.data ?? [], [packs.data]);
  const selectedPack = packList.find((p) => p.id === packId) ?? null;

  const counts = useMemo<VerificationPackCounts>(() => {
    if (selectedPack) return selectedPack.counts;
    return packList.reduce(
      (acc, p) => ({
        documents: acc.documents + p.counts.documents,
        verified: acc.verified + p.counts.verified,
        suspicious: acc.suspicious + p.counts.suspicious,
        processing: acc.processing + p.counts.processing,
        failed: acc.failed + p.counts.failed,
      }),
      EMPTY_COUNTS,
    );
  }, [packList, selectedPack]);

  const pipeline = useMemo<PipelineState>(() => {
    const inFlight: PipelineState["inFlight"] = {};
    for (const d of inFlightDocs) {
      const s = docStage(d);
      inFlight[s] = (inFlight[s] ?? 0) + 1;
    }
    return { inFlight, verified: counts.verified, suspicious: counts.suspicious, failed: counts.failed };
  }, [inFlightDocs, counts]);

  // the activity stream watches every document we know about
  const watched = useMemo(() => {
    const m = new Map<string, VerificationDocSummary>();
    for (const d of items) m.set(d.id, d);
    for (const d of inFlightDocs) m.set(d.id, d);
    return [...m.values()];
  }, [items, inFlightDocs]);
  const events = useActivityStream(watched);

  // ---- poll while anything is queued/processing
  const busy = inFlightDocs.length > 0 || items.some((d) => isInProgress(d.status)) || counts.processing > 0;
  const reloadList = list.reload;
  const reloadPacks = packs.reload;
  const reloadFlight = flight.reload;
  useEffect(() => {
    if (!busy && !kick) return;
    let first = true;
    const h = setInterval(() => {
      void reloadList();
      void reloadPacks();
      void reloadFlight();
      if (first) {
        first = false;
        setKick(0);
      }
    }, POLL_MS);
    return () => clearInterval(h);
  }, [busy, kick, reloadList, reloadPacks, reloadFlight]);

  const reloadAll = () => Promise.all([list.reload(), packs.reload(), flight.reload()]);

  const onUploaded = (res: VerificationUploadResponse) => {
    setStatusFilter("all");
    setSearch("");
    setQ("");
    setOffset(0);
    setPackId(res.pack.id);
    void reloadAll();
    setKick(Date.now());
  };

  const reverify = async () => {
    if (!packId) return;
    setReverifying(true);
    setActionError(null);
    try {
      await api.reverifyPack(packId);
      await reloadAll();
      setKick(Date.now());
    } catch (e) {
      setActionError(errorMessage(e));
    } finally {
      setReverifying(false);
    }
  };

  const [retrying, setRetrying] = useState<Set<string>>(new Set());
  const retry = async (docId: string) => {
    setRetrying((s) => new Set(s).add(docId));
    setActionError(null);
    try {
      await api.retryVerificationDocument(docId);
      await reloadAll();
      setKick(Date.now());
    } catch (e) {
      setActionError(errorMessage(e));
    } finally {
      setRetrying((s) => {
        const n = new Set(s);
        n.delete(docId);
        return n;
      });
    }
  };

  const clearFilters = () => {
    setStatusFilter("all");
    setPackId("");
    setSearch("");
    setQ("");
    setOffset(0);
  };

  const filtersActive = statusFilter !== "all" || !!packId || !!q;
  const nothingYet = !packs.loading && !list.loading && packList.length === 0 && total === 0 && !filtersActive;
  const pct = (n: number) => (counts.documents ? fmtPct(n / counts.documents, 0) : "—");
  const anyError = list.error || packs.error || flight.error || actionError;

  return (
    <div className="mx-auto max-w-[1600px] px-4 pb-12 pt-2 md:px-6">
      <PageHeader
        eyebrow="Examiner workspace"
        title={
          <>
            Verification <span className="text-gradient">command center</span>
          </>
        }
        subtitle="Upload a deal's documents and follow each one through the pipeline — read, classified, extracted and checked against the rulebook and the other documents in its pack."
        actions={
          <>
            <Link href="/dashboard/rules">
              <Button size="sm" variant="ghost">
                <BookOpen size={14} /> Rulebook
              </Button>
            </Link>
            {packId && (
              <Button size="sm" onClick={() => void reverify()} loading={reverifying} title="Re-run all rules on this pack">
                <RotateCcw size={14} /> Re-run checks
              </Button>
            )}
            <Button size="sm" onClick={() => void reloadAll()} loading={list.loading && !busy} aria-label="Refresh">
              <RefreshCw size={14} /> Refresh
            </Button>
          </>
        }
      />

      {/* ---- row 1: live pipeline + intake */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_400px]">
        <div className="flex min-w-0 flex-col gap-4">
          <PipelineFlow state={pipeline} scopeLabel={selectedPack ? selectedPack.name : "all packs"} />
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Kpi
              icon={FileStack}
              label="Documents"
              value={counts.documents}
              sub={selectedPack ? selectedPack.name : `${packList.length} pack${packList.length === 1 ? "" : "s"}`}
              tone="accent"
              index={0}
              active={statusFilter === "all"}
              onClick={() => setStatusFilter("all")}
            />
            <Kpi
              icon={ShieldCheck}
              label="Verified"
              value={counts.verified}
              sub={`${pct(counts.verified)} of documents`}
              tone="ok"
              index={1}
              active={statusFilter === "verified"}
              onClick={() => setStatusFilter("verified")}
            />
            <Kpi
              icon={ShieldExclamationPoint}
              label="Suspicious"
              value={counts.suspicious}
              sub={`${pct(counts.suspicious)} of documents`}
              tone="bad"
              index={2}
              active={statusFilter === "suspicious"}
              onClick={() => setStatusFilter("suspicious")}
            />
            <Kpi
              icon={counts.processing > 0 ? Loader2 : CircleX}
              spin={counts.processing > 0}
              label={counts.processing > 0 ? "In pipeline" : "Failed"}
              value={counts.processing > 0 ? counts.processing : counts.failed}
              sub={counts.processing > 0 ? (counts.failed ? `${counts.failed} failed` : "updating every 3 s") : "need a retry"}
              tone={counts.processing > 0 ? "accent" : counts.failed ? "warn" : "muted"}
              index={3}
              active={statusFilter === (counts.processing > 0 ? "in_progress" : "failed")}
              onClick={() => setStatusFilter(counts.processing > 0 ? "in_progress" : "failed")}
            />
          </div>
          <PackReference pack={selectedPack} />
        </div>
        <UploadCard packs={packList} onUploaded={onUploaded} />
      </div>

      {/* ---- row 2: document stream + activity */}
      <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_400px]">
        <section className="glass min-w-0 overflow-hidden">
          <div className="flex flex-wrap items-center gap-2 border-b border-line/10 px-4 py-3">
            <h2 className="mr-2 font-display text-sm font-semibold text-ink">Document stream</h2>
            <div className="flex rounded-xl border border-line/10 bg-haze/[0.03] p-0.5">
              {STATUS_FILTERS.map((s) => (
                <button
                  key={s.key}
                  type="button"
                  onClick={() => {
                    setStatusFilter(s.key);
                    setOffset(0);
                  }}
                  className={cn(
                    "relative rounded-lg px-2.5 py-1 text-xs font-medium transition-colors",
                    statusFilter === s.key ? "text-ink" : "text-muted hover:text-ink",
                  )}
                >
                  {statusFilter === s.key && (
                    <motion.span
                      layoutId="stream-filter"
                      className="absolute inset-0 rounded-lg border border-accent/30 bg-accent/15"
                      transition={{ type: "spring", stiffness: 400, damping: 32 }}
                    />
                  )}
                  <span className="relative">{s.label}</span>
                </button>
              ))}
            </div>
            <div className="w-48">
              <Select
                value={packId}
                onChange={(e) => {
                  setPackId(e.target.value);
                  setOffset(0);
                }}
                className="h-8 text-xs"
                aria-label="Pack"
              >
                <option value="">All packs</option>
                {packList.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.counts.documents})
                  </option>
                ))}
              </Select>
            </div>
            <div className="relative w-64">
              <Search size={13} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-faint" />
              <Input
                placeholder="Filename, document no., party…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="h-8 pl-8 text-xs"
                aria-label="Search documents"
              />
            </div>
            <span className="ml-auto flex items-center gap-2 font-mono text-[11px] text-muted">
              {busy && (
                <span className="flex items-center gap-1.5 text-accent">
                  <span className="relative flex h-1.5 w-1.5">
                    <span className="absolute inset-0 rounded-full bg-accent animate-pulse-ring" />
                    <span className="relative h-1.5 w-1.5 rounded-full bg-accent" />
                  </span>
                  live
                </span>
              )}
              {total} doc{total === 1 ? "" : "s"}
            </span>
          </div>

          {anyError && (
            <div className="p-3">
              <ErrorBanner error={anyError} onRetry={list.error || packs.error || flight.error ? () => void reloadAll() : undefined} />
            </div>
          )}

          <div className="hidden grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)_150px_120px_44px] gap-4 border-b border-line/10 px-4 py-2 text-[10px] font-medium uppercase tracking-[0.14em] text-faint lg:grid">
            <span>Document</span>
            <span>Pipeline</span>
            <span>Checks</span>
            <span>Verdict</span>
            <span className="sr-only">Actions</span>
          </div>

          <ul className="divide-y divide-line/[0.07]">
            <AnimatePresence initial={false}>
              {items.map((d, i) => (
                <DocRow key={d.id} doc={d} index={i} retrying={retrying.has(d.id)} onRetry={() => void retry(d.id)} />
              ))}
            </AnimatePresence>
          </ul>

          {list.loading && !list.data && (
            <div className="p-10 text-center">
              <Spinner label="Loading documents…" />
            </div>
          )}
          {nothingYet && (
            <EmptyState
              title="No documents yet"
              description={
                <>
                  Drop the trade documents of one deal into the upload portal — LC application, invoices, transport documents,
                  certificates; multi-document PDFs and ZIPs are fine — and watch them move through the pipeline above.
                </>
              }
            />
          )}
          {!nothingYet && !list.loading && !list.error && items.length === 0 && (
            <EmptyState
              title="No documents match these filters"
              description="Clear the status, pack or search to see more documents."
              action={
                filtersActive ? (
                  <Button size="xs" onClick={clearFilters}>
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

        <div className="flex min-w-0 flex-col gap-4">
          <LiveActivity events={events} className="h-[420px]" />
          <Legend />
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------------------------------------ */

const TONE: Record<string, string> = {
  accent: "--accent",
  ok: "--ok",
  bad: "--bad",
  warn: "--warn",
  muted: "--faint",
};

function Kpi({
  icon: Icon,
  label,
  value,
  sub,
  tone,
  index,
  active,
  spin,
  onClick,
}: {
  icon: LucideIcon;
  label: string;
  value: number;
  sub?: string;
  tone: keyof typeof TONE;
  index: number;
  active?: boolean;
  spin?: boolean;
  onClick?: () => void;
}) {
  const c = TONE[tone];
  return (
    <motion.button
      type="button"
      onClick={onClick}
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: 0.05 * index, type: "spring", stiffness: 240, damping: 24 }}
      whileHover={{ y: -3 }}
      whileTap={{ scale: 0.98 }}
      className={cn(
        "glass group relative overflow-hidden px-4 py-3.5 text-left transition-shadow",
        active ? "shadow-lift" : "hover:shadow-lift",
      )}
      style={active ? { borderColor: `rgb(var(${c}) / 0.45)` } : undefined}
    >
      <span
        aria-hidden="true"
        className="pointer-events-none absolute -right-8 -top-8 h-24 w-24 rounded-full opacity-40 blur-2xl transition-opacity group-hover:opacity-70"
        style={{ background: `rgb(var(${c}) / 0.5)` }}
      />
      <div className="relative flex items-center justify-between">
        <span className="text-[11px] font-medium uppercase tracking-[0.14em] text-muted">{label}</span>
        <Icon size={16} strokeWidth={1.8} className={cn(spin && "animate-spin")} style={{ color: `rgb(var(${c}))` }} />
      </div>
      <div className="relative mt-2 font-display text-3xl font-semibold tabular-nums text-ink">
        <AnimatedNumber value={value} />
      </div>
      <div className="relative mt-0.5 h-4 truncate text-[11px] text-faint">{sub ?? ""}</div>
    </motion.button>
  );
}

function PackReference({ pack }: { pack: VerificationPack | null }) {
  if (!pack) return null;
  const ref = pack.reference;
  if (ref) {
    const parts: [string, string | null | undefined][] = [
      ["LC", ref.lc_number],
      ["Applicant", ref.applicant],
      ["Beneficiary", ref.beneficiary],
      ["Amount", ref.amount ? fmtMoney(ref.amount, ref.currency) : null],
    ];
    return (
      <div className="glass flex flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
        <span className="eyebrow">LC terms · from this pack</span>
        {parts
          .filter(([, v]) => v)
          .map(([k, v]) => (
            <span key={k} className="text-xs">
              <span className="text-faint">{k} </span>
              <span className="font-medium text-ink">{v}</span>
            </span>
          ))}
      </div>
    );
  }
  if (pack.counts.documents === 0) return null;
  const reading = pack.counts.processing > 0;
  return (
    <div
      className={cn(
        "flex items-start gap-2 rounded-2xl border px-4 py-3 text-xs",
        reading ? "border-accent/25 bg-accent/[0.07] text-ink/80" : "border-warn/30 bg-warn/[0.08] text-ink/80",
      )}
    >
      <Info size={14} className={cn("mt-px shrink-0", reading ? "text-accent" : "text-warn")} />
      {reading
        ? "Documents are still being read — the LC terms appear here once the MT700 or LC application has been processed."
        : pack.counts.failed > 0
          ? "No credit (MT700 or LC application) has been read in this pack yet — some documents failed. Use “Re-run checks” to retry them."
          : "No credit in this pack — cross-checks against LC terms cannot run. Upload the MT700 (.txt) or the LC application to the same pack."}
    </div>
  );
}

function DocRow({
  doc: d,
  index,
  retrying,
  onRetry,
}: {
  doc: VerificationDocSummary;
  index: number;
  retrying: boolean;
  onRetry: () => void;
}) {
  const router = useRouter();
  const href = `/dashboard/documents/${d.id}`;
  const effective = d.review?.decision ?? d.status;
  const running = isInProgress(d.status);
  const keyFields = keyFieldsLine(d);
  return (
    <motion.li
      layout="position"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, height: 0 }}
      transition={{ delay: Math.min(index, 12) * 0.025, type: "spring", stiffness: 260, damping: 28 }}
      onClick={() => router.push(href)}
      className={cn(
        "group relative grid cursor-pointer grid-cols-1 items-center gap-3 px-4 py-3 transition-colors hover:bg-haze/[0.035]",
        "lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)_150px_120px_44px] lg:gap-4",
      )}
    >
      {/* accent rail */}
      <span
        aria-hidden="true"
        className={cn(
          "absolute bottom-2 left-0 top-2 w-[2px] rounded-full opacity-0 transition-opacity group-hover:opacity-100",
          effective === "suspicious" || effective === "failed" ? "bg-bad" : effective === "verified" ? "bg-ok" : "bg-accent",
        )}
      />
      <div className="flex min-w-0 items-center gap-3">
        <ScoreRing score={running ? null : d.score} size={38} stroke={3.5} />
        <div className="min-w-0">
          <div className="flex items-baseline gap-2">
            <Link
              href={href}
              onClick={(e) => e.stopPropagation()}
              className="truncate text-[13px] font-medium text-ink transition-colors group-hover:text-accent"
              title={d.filename}
            >
              {running && d.doc_type === "other" ? d.filename : d.doc_type_label}
            </Link>
            {isPartOfFile(d) && (
              <span className="shrink-0 font-mono text-[10px] text-faint" title={`Pages ${d.page_from}–${d.page_to} of ${d.file_page_count}`}>
                {pageRangeLabel(d.page_from, d.page_to)}
              </span>
            )}
            {!running && d.doc_type_confidence < 0.7 && (
              <span className="shrink-0 rounded bg-warn/15 px-1 text-[10px] text-warn" title={`Classification confidence ${fmtPct(d.doc_type_confidence, 0)}`}>
                low confidence
              </span>
            )}
          </div>
          <div className="truncate text-[11px] text-muted" title={keyFields || d.filename}>
            {!(running && d.doc_type === "other") && <span className="text-faint">{d.filename}</span>}
            {keyFields && <span> · {keyFields}</span>}
          </div>
          {d.status === "suspicious" && d.headline && (
            <div className="truncate text-[11px] text-bad" title={d.headline}>
              {d.headline}
            </div>
          )}
          {d.status === "failed" && d.error && (
            <div className="truncate text-[11px] text-bad/80" title={d.error}>
              {d.error}
            </div>
          )}
        </div>
      </div>

      <div className="min-w-0">
        <StageTrack doc={d} />
        <div className="mt-1 truncate font-mono text-[10px] text-faint">
          {d.pack_name} · {relativeTime(d.uploaded_at)}
        </div>
      </div>

      <div>{running ? <span className="shimmer-bar block h-1.5 w-24 rounded-full" /> : <CheckCounts counts={d.counts} />}</div>

      <div>
        <VerificationTag status={d.status} review={d.review} />
      </div>

      <div className="flex justify-end" onClick={(e) => e.stopPropagation()}>
        <button
          type="button"
          disabled={running || retrying}
          onClick={onRetry}
          title={running ? "Already being processed" : "Read this document again with the AI and re-check its pack (uses AI quota)"}
          aria-label={`Retry ${d.filename}`}
          className={cn(
            "flex h-8 w-8 items-center justify-center rounded-lg border transition-all disabled:cursor-not-allowed disabled:opacity-30",
            d.status === "failed"
              ? "border-accent/40 bg-accent/15 text-accent hover:shadow-glow"
              : "border-line/10 text-faint opacity-0 hover:border-line/25 hover:text-ink group-hover:opacity-100",
          )}
        >
          <RotateCcw size={14} className={cn(retrying && "animate-spin")} />
        </button>
      </div>
    </motion.li>
  );
}

function Legend() {
  return (
    <div className="glass px-5 py-4 text-xs leading-5 text-muted">
      <div className="eyebrow mb-2">Reading the verdict</div>
      <p>
        <span className="font-medium text-ok">Verified</span> — every applicable rule passed.{" "}
        <span className="font-medium text-bad">Suspicious</span> — at least one check failed or raised a warning.{" "}
        <span className="font-medium text-manual">Check manually</span> — can&apos;t be confirmed from the document alone (e.g.
        registry look-ups). Open a document to see the evidence on the page.
      </p>
    </div>
  );
}
