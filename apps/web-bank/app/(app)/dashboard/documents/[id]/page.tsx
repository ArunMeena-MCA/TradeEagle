"use client";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { ArrowLeft, Check, ChevronDown, CircleX, FileText, RefreshCw } from "lucide-react";
import {
  errorMessage,
  type BBox,
  type CheckResult,
  type FileContent,
  type VerificationDocDetail,
} from "@tradeeagle/api-client";
import {
  Button,
  ErrorBanner,
  PageSpinner,
  PdfViewer,
  Spinner,
  Tabs,
  cn,
  fmtDateTime,
  fmtPct,
  useAsync,
  type PdfFocus,
  type PdfHighlight,
  type PdfViewerHandle,
} from "@tradeeagle/ui";
import { useAuth } from "@/lib/auth-context";
import { STAGES, STAGE_INDEX, docStage, stageMeta } from "@/lib/stages";
import { ScoreRing } from "@/components/fx/ScoreRing";
import { ChecksTab, checkKey, isLocalEvidence, type ViewerJump } from "@/components/verification/ChecksTab";
import { ExtractedTab, FileInfoTab, OcrTab } from "@/components/verification/DataTabs";
import { ReviewPanel, SummaryBox } from "@/components/verification/SummaryPanels";
import {
  CheckCounts,
  FIELD_COLOR,
  FIELD_REVIEW_COLOR,
  OCR_LOW_CONFIDENCE,
  OUTCOME_COLORS,
  VerificationTag,
  isInProgress,
  isPartOfFile,
  keyFieldsLine,
  pageRangeLabel,
  parseBBoxParam,
} from "@/components/verification/shared";

type RightTab = "checks" | "extracted" | "ocr" | "file";

export default function VerificationDocumentPage() {
  return (
    <Suspense fallback={<PageSpinner label="Loading document…" />}>
      <DocumentRoute />
    </Suspense>
  );
}

function DocumentRoute() {
  const { id } = useParams<{ id: string }>();
  const sp = useSearchParams();
  const pageParam = parseInt(sp.get("page") ?? "", 10);
  const focusPage = Number.isFinite(pageParam) && pageParam > 0 ? pageParam : null;
  const focusBBox = parseBBoxParam(sp.get("bbox"));
  // Remount per document / deep-link so all viewer state starts fresh.
  return <DocumentView key={`${id}?${sp.toString()}`} id={id} focusPage={focusPage} focusBBox={focusBBox} />;
}

function DocumentView({ id, focusPage, focusBBox }: { id: string; focusPage: number | null; focusBBox: BBox | null }) {
  const { api } = useAuth();

  const doc = useAsync(() => api.getVerificationDocument(id), [id]);
  const d = doc.data;

  const [tab, setTab] = useState<RightTab>("checks");
  const [selectedCheck, setSelectedCheck] = useState<string | null>(null);
  const [selectedField, setSelectedField] = useState<string | null>(null);
  const [showFields, setShowFields] = useState(false);
  const [showEvidence, setShowEvidence] = useState(true);
  const [showSummary, setShowSummary] = useState(true);
  const [focus, setFocus] = useState<PdfFocus | null>(null);
  const viewerRef = useRef<PdfViewerHandle>(null);

  // ---- poll while processing
  const inProgress = !!d && isInProgress(d.status);
  const reload = doc.reload;
  useEffect(() => {
    if (!inProgress) return;
    const h = setInterval(() => void reload(), 3000);
    return () => clearInterval(h);
  }, [inProgress, reload]);

  // ---- file bytes
  const [file, setFile] = useState<FileContent | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  useEffect(() => {
    const ctrl = new AbortController();
    api
      .getVerificationFile(id, ctrl.signal)
      .then(setFile)
      .catch((e) => {
        if ((e as Error)?.name !== "AbortError") setFileError(errorMessage(e));
      });
    return () => ctrl.abort();
  }, [api, id]);

  // ---- deep-link flash (?page=&bbox=) once the file is there
  useEffect(() => {
    if (file && focusPage) setFocus({ page_no: focusPage, bbox: focusBBox, nonce: Date.now() });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [file]);

  const jump = useCallback((t: ViewerJump) => {
    setFocus({ page_no: t.page_no, bbox: t.bbox, nonce: Date.now() });
  }, []);

  const selectCheck = useCallback(
    (key: string | null, r: CheckResult | null) => {
      setSelectedCheck(key);
      if (!key || !r || !d) return;
      setTab("checks");
      const ev = r.evidence.find((e) => isLocalEvidence(e, d.id) && e.page_no);
      if (ev?.page_no) jump({ page_no: ev.page_no, bbox: ev.bbox });
    },
    [d, jump],
  );

  const highlights = useMemo<PdfHighlight[]>(() => {
    if (!d) return [];
    const hs: PdfHighlight[] = [];
    if (showFields) {
      for (const f of d.fields) {
        if (!f.bbox || !f.page_no) continue;
        hs.push({
          id: `f:${f.name}`,
          page_no: f.page_no,
          bbox: f.bbox,
          color: f.needs_review ? FIELD_REVIEW_COLOR : FIELD_COLOR,
          label: f.label,
          active: f.name === selectedField,
        });
      }
    } else if (selectedField) {
      const f = d.fields.find((x) => x.name === selectedField);
      if (f?.bbox && f.page_no)
        hs.push({ id: `f:${f.name}`, page_no: f.page_no, bbox: f.bbox, color: FIELD_COLOR, label: f.label, active: true });
    }
    if (showEvidence) {
      d.results.forEach((r, ri) => {
        const key = checkKey(r, ri);
        // Selected check: its evidence. Nothing selected: evidence of every failed / warning check.
        if (selectedCheck ? key !== selectedCheck : r.outcome !== "fail" && r.outcome !== "warn") return;
        r.evidence.forEach((ev, i) => {
          if (!ev.bbox || !ev.page_no || !isLocalEvidence(ev, d.id)) return;
          hs.push({
            id: `c:${key}:${i}`,
            page_no: ev.page_no,
            bbox: ev.bbox,
            color: OUTCOME_COLORS[r.outcome],
            label: ev.field ? `${r.title} · ${ev.field}` : r.title,
            active: key === selectedCheck,
          });
        });
      });
    }
    return hs;
  }, [d, showFields, showEvidence, selectedField, selectedCheck]);

  const onHighlightClick = (h: PdfHighlight) => {
    if (!h.id || !d) return;
    if (h.id.startsWith("f:")) {
      setTab("extracted");
      setSelectedField(h.id.slice(2));
    } else if (h.id.startsWith("c:")) {
      const key = h.id.slice(2, h.id.lastIndexOf(":"));
      setTab("checks");
      setSelectedCheck(key);
    }
  };

  if (doc.loading && !d) return <PageSpinner label="Loading document…" />;
  if (doc.error && !d)
    return (
      <div className="mx-auto max-w-3xl space-y-3 px-4 pt-4 md:px-6">
        <BackLink />
        <ErrorBanner error={doc.error} onRetry={() => void doc.reload()} />
      </div>
    );
  if (!d) return null;

  const failedOrWarn = d.counts.failed + d.counts.warnings;
  const lowOcr = d.pages.reduce((n, p) => n + p.lines.filter((l) => l.confidence < OCR_LOW_CONFIDENCE).length, 0);
  const fieldsReview = d.fields.filter((f) => f.needs_review).length;
  const tamper = d.file_info.incremental_updates > 0 || (!!d.file_info.created && !!d.file_info.modified && d.file_info.created !== d.file_info.modified);
  const keyFields = keyFieldsLine(d);

  return (
    <div className="mx-auto flex min-h-full max-w-[1700px] flex-col px-4 pb-10 pt-2 md:px-6">
      <BackLink />

      {/* ---- header */}
      <motion.header
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ type: "spring", stiffness: 220, damping: 26 }}
        className="glass-strong edge-glow mt-3 p-5"
      >
        <div className="flex flex-wrap items-start gap-x-6 gap-y-4">
          <ScoreRing score={inProgress ? null : d.score} size={72} stroke={5} />
          <div className="min-w-0 flex-1">
            <div className="eyebrow">{d.pack_name}</div>
            <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1.5">
              <h1 className="font-display text-xl font-semibold tracking-tight text-ink sm:text-2xl">
                {inProgress && d.doc_type === "other" ? "Identifying document…" : d.doc_type_label}
              </h1>
              <VerificationTag status={d.status} review={d.review} size="lg" />
              {d.doc_type_confidence < 0.7 && !inProgress && (
                <span className="rounded-full border border-warn/30 bg-warn/10 px-2 py-0.5 text-[11px] text-warn">
                  type uncertain · {fmtPct(d.doc_type_confidence, 0)}
                </span>
              )}
            </div>
            <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
              <span className="flex min-w-0 items-center gap-1.5" title={d.filename}>
                <FileText size={12} className="shrink-0 text-faint" />
                <span className="truncate">{d.filename}</span>
                {isPartOfFile(d) && (
                  <span className="font-mono text-[10px] text-faint">
                    {pageRangeLabel(d.page_from, d.page_to)} of {d.file_page_count}
                  </span>
                )}
              </span>
              {keyFields && <span className="text-ink/80">{keyFields}</span>}
              {!inProgress && <CheckCounts counts={d.counts} />}
              <span className="text-faint">Uploaded {fmtDateTime(d.uploaded_at)}</span>
            </div>
            {d.headline && (
              <p className={cn("mt-2 text-sm", d.status === "suspicious" ? "font-medium text-bad" : "text-ink/80")}>{d.headline}</p>
            )}
          </div>
          <ReviewPanel
            review={d.review}
            canReview
            disabled={inProgress || d.status === "failed"}
            onSubmit={async (decision, note) => {
              const updated = await api.reviewVerificationDocument(d.id, { decision, note });
              doc.setData((prev) => ({ ...(prev as VerificationDocDetail), ...updated }));
            }}
          />
        </div>

        {/* ---- the pipeline for this document */}
        <StageTimeline doc={d} />
      </motion.header>

      <AnimatePresence>
        {d.status === "failed" && (
          <motion.div
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            className="mt-3 flex items-center gap-2 rounded-2xl border border-bad/35 bg-bad/10 px-4 py-2.5 text-xs text-bad"
          >
            <CircleX size={14} className="shrink-0" /> Processing failed at <b>{stageMeta(d.stage).label.toLowerCase()}</b>
            {d.error ? <span className="text-ink/80">— {d.error}</span> : "."}
          </motion.div>
        )}
      </AnimatePresence>

      {/* ---- summary */}
      {!inProgress && (
        <section className="mt-4">
          <div className="mb-2 flex items-center gap-3">
            <h2 className="eyebrow">Verification summary</h2>
            <span className="text-xs text-muted">
              {d.status === "verified"
                ? `All ${d.counts.passed} applicable checks passed${d.counts.manual ? `; ${d.counts.manual} item(s) to confirm by hand` : ""}.`
                : d.status === "suspicious"
                  ? `${failedOrWarn} check${failedOrWarn === 1 ? "" : "s"} raised doubts (${d.counts.failed} failed, ${d.counts.warnings} warning${d.counts.warnings === 1 ? "" : "s"}).`
                  : ""}
            </span>
            <button
              type="button"
              className="ml-auto flex items-center gap-1 text-xs text-muted transition-colors hover:text-ink"
              onClick={() => setShowSummary((v) => !v)}
            >
              {showSummary ? "Hide" : "Show"}
              <ChevronDown size={13} className={cn("transition-transform", showSummary && "rotate-180")} />
            </button>
          </div>
          <AnimatePresence initial={false}>
            {showSummary && (
              <motion.div
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: "auto" }}
                exit={{ opacity: 0, height: 0 }}
                className="overflow-hidden"
              >
                <SummaryBox doc={d} onSelectCheck={(key, r) => selectCheck(key, r)} />
              </motion.div>
            )}
          </AnimatePresence>
        </section>
      )}

      {/* ---- viewer + evidence tabs */}
      <div className="glass mt-4 grid h-[calc(100vh-7rem)] min-h-[560px] grid-cols-1 overflow-hidden lg:grid-cols-[minmax(0,1fr)_440px] xl:grid-cols-[minmax(0,1fr)_500px]">
        <section className="min-h-0 min-w-0 border-r border-line/10 bg-void/40">
          {fileError ? (
            <ErrorBanner error={fileError} className="m-3" />
          ) : (
            <PdfViewer
              ref={viewerRef}
              source={file?.data ?? null}
              mimeType={file?.contentType ?? d.file_info.mime}
              highlights={highlights}
              initialPage={focusPage ?? d.page_from}
              focus={focus}
              onHighlightClick={onHighlightClick}
              pageRange={isPartOfFile(d) ? { from: d.page_from, to: d.page_to } : null}
              toolbarExtra={
                <>
                  {isPartOfFile(d) && (
                    <button type="button" className="text-accent hover:underline" onClick={() => viewerRef.current?.goToPage(d.page_from)}>
                      Go to start
                    </button>
                  )}
                  <Toggle checked={showFields} onChange={setShowFields} color={FIELD_COLOR} label="Fields" />
                  <Toggle checked={showEvidence} onChange={setShowEvidence} color={OUTCOME_COLORS.fail} label="Evidence" />
                </>
              }
            />
          )}
        </section>
        <aside className="flex min-h-0 flex-col">
          <Tabs<RightTab>
            items={[
              { key: "checks", label: "Checks", count: d.results.filter((r) => r.outcome !== "na").length },
              { key: "extracted", label: "Extracted", count: fieldsReview || undefined },
              { key: "ocr", label: "OCR text", count: lowOcr || undefined },
              { key: "file", label: tamper ? "File info (!)" : "File info" },
            ]}
            active={tab}
            onChange={setTab}
          />
          <div className="min-h-0 flex-1">
            {inProgress ? (
              <div className="flex h-full flex-col items-center justify-center gap-3 p-8 text-center">
                <Spinner />
                <p className="text-sm text-ink">{stageMeta(d.stage).label}…</p>
                <p className="max-w-xs text-xs text-muted">{stageMeta(d.stage).detail}. Results appear here when the checks finish.</p>
              </div>
            ) : (
              <>
                {tab === "checks" && (
                  <ChecksTab results={d.results} currentId={d.id} selectedKey={selectedCheck} onSelect={selectCheck} onJump={jump} />
                )}
                {tab === "extracted" && (
                  <ExtractedTab fields={d.fields} selectedName={selectedField} onSelect={setSelectedField} onJump={jump} />
                )}
                {tab === "ocr" && <OcrTab pages={d.pages} onJump={jump} />}
                {tab === "file" && <FileInfoTab doc={d} />}
              </>
            )}
          </div>
        </aside>
      </div>
      <div className="mt-2 flex justify-end">
        <Button size="xs" variant="ghost" onClick={() => void doc.reload()} loading={doc.loading}>
          <RefreshCw size={12} /> Refresh
        </Button>
      </div>
    </div>
  );
}

function BackLink() {
  return (
    <Link href="/dashboard" className="inline-flex items-center gap-1 text-xs text-muted transition-colors hover:text-accent">
      <ArrowLeft size={13} /> Command center
    </Link>
  );
}

function Toggle({ checked, onChange, color, label }: { checked: boolean; onChange: (v: boolean) => void; color: string; label: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      onClick={() => onChange(!checked)}
      className={cn(
        "flex items-center gap-1.5 rounded-full border px-2 py-0.5 transition-colors",
        checked ? "border-line/25 bg-haze/[0.06] text-ink" : "border-line/10 text-faint hover:text-muted",
      )}
    >
      <span className="inline-block h-2 w-2 rounded-full" style={{ background: color, opacity: checked ? 1 : 0.35 }} />
      {label}
    </button>
  );
}

/** Large per-document pipeline: each step lit as the backend commits it; the current one pulses. */
function StageTimeline({ doc: d }: { doc: VerificationDocDetail }) {
  const current = STAGE_INDEX[docStage(d)] ?? 0;
  const failed = d.status === "failed";
  const finished = d.status === "verified" || d.status === "suspicious";
  const endTone = d.status === "verified" ? "ok" : "bad";
  return (
    <ol className="mt-5 grid grid-cols-3 gap-y-4 border-t border-line/10 pt-4 sm:grid-cols-6">
      {STAGES.map((s, i) => {
        const done = i < current || (finished && i === current);
        const active = i === current && !finished;
        const tone = failed && active ? "bad" : s.key === "done" && finished ? endTone : "accent";
        const lit = done || active;
        const Icon = s.icon;
        return (
          <li key={s.key} className="relative flex flex-col items-center text-center" title={s.detail}>
            {i > 0 && (
              <span className="absolute right-1/2 top-[17px] hidden h-px w-full bg-line/10 sm:block" aria-hidden="true">
                <motion.span
                  className="block h-full bg-accent"
                  initial={false}
                  animate={{ width: i <= current ? "100%" : "0%" }}
                  transition={{ duration: 0.5, ease: "easeOut" }}
                />
              </span>
            )}
            <motion.span
              initial={false}
              animate={{ scale: active ? 1.08 : 1 }}
              className="relative z-[1] flex h-9 w-9 items-center justify-center rounded-xl border"
              style={{
                borderColor: lit ? `rgb(var(--${tone}) / 0.55)` : "rgb(var(--line) / 0.15)",
                background: lit ? `rgb(var(--${tone}) / 0.14)` : "rgb(var(--panel))",
                color: lit ? `rgb(var(--${tone}))` : "rgb(var(--faint))",
                boxShadow: active ? `0 0 22px -4px rgb(var(--${tone}) / 0.7)` : undefined,
              }}
            >
              {active && !failed && <span className="absolute inset-0 rounded-xl border border-accent/60 animate-pulse-ring" />}
              {failed && active ? <CircleX size={16} /> : done && s.key !== "done" ? <Check size={16} strokeWidth={2.4} /> : <Icon size={16} strokeWidth={1.8} />}
            </motion.span>
            <span className={cn("mt-2 text-xs font-medium", lit ? "text-ink" : "text-faint")}>
              {s.key === "done" && finished ? (d.status === "verified" ? "Verified" : "Suspicious") : s.label}
            </span>
            <span className="mt-0.5 hidden max-w-[150px] text-[10px] leading-4 text-faint md:block">
              {active ? (failed ? "Failed here" : "In progress…") : s.detail}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
