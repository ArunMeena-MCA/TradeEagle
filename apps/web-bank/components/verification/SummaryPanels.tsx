"use client";
import { useState, type ReactNode } from "react";
import {
  errorMessage,
  type CheckResult,
  type VerificationDocDetail,
  type VerificationReview,
} from "@tradeeagle/api-client";
import { Button, ErrorBanner, Field, Modal, SeverityBadge, Textarea, cn, fmtDateTime } from "@tradeeagle/ui";
import { Eye, ShieldCheck, ShieldExclamationPoint } from "lucide-react";
import { EyeIcon } from "./shared";
import { OutcomeGlyph, checkKey } from "./ChecksTab";

const PASSED_PREVIEW = 5;

/**
 * The key monitoring view: what makes this document verified, what is doubtful, and what must be
 * checked by hand.
 */
export function SummaryBox({
  doc,
  onSelectCheck,
}: {
  doc: VerificationDocDetail;
  onSelectCheck: (key: string, r: CheckResult) => void;
}) {
  const [showAllPassed, setShowAllPassed] = useState(false);
  const indexed = doc.results.map((r, i) => ({ r, key: checkKey(r, i) }));
  const passed = indexed.filter((x) => x.r.outcome === "pass");
  const doubtful = indexed.filter((x) => x.r.outcome === "fail" || x.r.outcome === "warn");
  const manual = indexed.filter((x) => x.r.outcome === "manual");
  const visiblePassed = showAllPassed ? passed : passed.slice(0, PASSED_PREVIEW);
  const manualTotal = manual.length + doc.manual_checks.length;

  return (
    <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
      <SummaryColumn
        tone="green"
        title="Why it’s verified"
        count={passed.length}
        empty="No checks passed yet."
      >
        <ul className="space-y-0.5">
          {visiblePassed.map(({ r, key }) => (
            <li key={key}>
              <button
                type="button"
                onClick={() => onSelectCheck(key, r)}
                className="flex w-full items-start gap-1.5 rounded px-1 py-0.5 text-left text-xs text-ink hover:bg-ok/10"
                title={r.message}
              >
                <OutcomeGlyph outcome="pass" className="mt-px" />
                <span className="min-w-0">{r.title}</span>
              </button>
            </li>
          ))}
        </ul>
        {passed.length > PASSED_PREVIEW && (
          <button
            type="button"
            className="mt-1 px-1 text-[11px] font-medium text-ok hover:underline"
            onClick={() => setShowAllPassed((v) => !v)}
          >
            {showAllPassed ? "Show fewer" : `Show all ${passed.length} passed checks`}
          </button>
        )}
      </SummaryColumn>

      <SummaryColumn tone="red" title="What is doubtful" count={doubtful.length} empty="Nothing doubtful — no failed checks or warnings.">
        <ul className="space-y-1">
          {doubtful.map(({ r, key }) => (
            <li key={key}>
              <button
                type="button"
                onClick={() => onSelectCheck(key, r)}
                className="flex w-full items-start gap-1.5 rounded px-1 py-0.5 text-left hover:bg-bad/10"
              >
                <OutcomeGlyph outcome={r.outcome} className="mt-px" />
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center gap-1 text-xs font-semibold text-ink">
                    {r.title}
                    <SeverityBadge severity={r.severity} className="text-[9px]" />
                  </span>
                  {r.message && (
                    <span className={cn("block text-[11px]", r.outcome === "fail" ? "text-bad" : "text-warn")}>
                      {r.message}
                    </span>
                  )}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </SummaryColumn>

      <SummaryColumn tone="violet" title="Check manually" count={manualTotal} empty="No manual checks required.">
        <ul className="space-y-1.5">
          {manual.map(({ r, key }) => (
            <li key={key}>
              <button
                type="button"
                onClick={() => onSelectCheck(key, r)}
                className="flex w-full items-start gap-1.5 rounded px-1 py-0.5 text-left hover:bg-manual/10"
              >
                <EyeIcon className="mt-0.5 shrink-0 text-manual" />
                <span className="min-w-0">
                  <span className="block text-xs font-semibold text-ink">{r.title}</span>
                  {r.message && <span className="block text-[11px] text-ink/80">{r.message}</span>}
                </span>
              </button>
            </li>
          ))}
          {doc.manual_checks.map((m) => (
            <li key={m.id} className="rounded border border-manual/25 bg-haze/[0.03] px-2 py-1.5">
              <div className="flex items-start gap-1.5">
                <EyeIcon className="mt-0.5 shrink-0 text-manual" />
                <div className="min-w-0 text-[11px] text-ink/80">
                  <div className="text-xs font-semibold text-ink">{m.title}</div>
                  {m.why && (
                    <div>
                      <span className="font-medium text-muted">Why: </span>
                      {m.why}
                    </div>
                  )}
                  {m.how && (
                    <div>
                      <span className="font-medium text-muted">How: </span>
                      {m.how}
                    </div>
                  )}
                  {m.external_source && (
                    <div className="mt-0.5 inline-block rounded bg-manual/15 px-1 text-[10px] font-medium text-manual">
                      Source: {m.external_source}
                    </div>
                  )}
                </div>
              </div>
            </li>
          ))}
        </ul>
      </SummaryColumn>
    </div>
  );
}

const COLUMN_TONES = {
  green: { v: "--ok", icon: ShieldCheck },
  red: { v: "--bad", icon: ShieldExclamationPoint },
  violet: { v: "--manual", icon: Eye },
} as const;

function SummaryColumn({
  tone,
  title,
  count,
  empty,
  children,
}: {
  tone: keyof typeof COLUMN_TONES;
  title: string;
  count: number;
  empty: string;
  children: ReactNode;
}) {
  const t = COLUMN_TONES[tone];
  const Icon = t.icon;
  return (
    <section
      className="glass relative flex max-h-72 min-h-0 flex-col overflow-hidden"
      style={{ borderColor: count ? `rgb(var(${t.v}) / 0.28)` : undefined }}
    >
      <span
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-0 h-px"
        style={{ background: `linear-gradient(90deg, transparent, rgb(var(${t.v}) / 0.8), transparent)`, opacity: count ? 1 : 0.3 }}
      />
      <h2 className="flex items-center gap-2 px-4 pb-1.5 pt-3 text-[11px] font-semibold uppercase tracking-[0.14em]" style={{ color: `rgb(var(${t.v}))` }}>
        <Icon size={14} strokeWidth={2} />
        {title}
        <span
          className="ml-auto rounded-full px-2 font-mono text-[10px] leading-5"
          style={count ? { background: `rgb(var(${t.v}) / 0.18)`, color: `rgb(var(${t.v}))` } : undefined}
        >
          {count}
        </span>
      </h2>
      <div className="pane-scroll min-h-0 flex-1 overflow-y-auto px-2.5 pb-3">
        {count === 0 ? <p className="px-1.5 text-xs text-faint">{empty}</p> : children}
      </div>
    </section>
  );
}

// ------------------------------------------------------------------ review

export function ReviewPanel({
  review,
  canReview,
  disabled,
  onSubmit,
}: {
  review: VerificationReview | null;
  canReview: boolean;
  disabled?: boolean;
  onSubmit: (decision: "verified" | "suspicious", note: string) => Promise<void>;
}) {
  const [decision, setDecision] = useState<"verified" | "suspicious" | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const close = () => {
    setDecision(null);
    setNote("");
    setError(null);
  };

  const submit = async () => {
    if (!decision) return;
    if (!note.trim()) {
      setError("A note is required — explain what you checked.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await onSubmit(decision, note.trim());
      close();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col items-end gap-1.5">
      <div className="flex gap-1.5">
        <Button
          size="sm"
          variant="success"
          disabled={!canReview || disabled}
          title={canReview ? undefined : "Requires the examiner role"}
          onClick={() => setDecision("verified")}
        >
          <ShieldCheck size={14} /> Confirm verified
        </Button>
        <Button
          size="sm"
          variant="danger"
          disabled={!canReview || disabled}
          title={canReview ? undefined : "Requires the examiner role"}
          onClick={() => setDecision("suspicious")}
        >
          <ShieldExclamationPoint size={14} /> Mark suspicious
        </Button>
      </div>
      {review && (
        <div
          className={cn(
            "max-w-md rounded-xl border px-3 py-1.5 text-[11px]",
            review.decision === "verified" ? "border-ok/25 bg-ok/10 text-ok" : "border-bad/25 bg-bad/10 text-bad",
          )}
        >
          <span className="font-semibold">Reviewed: {review.decision}</span> by {review.by} · {fmtDateTime(review.at)}
          <div className="text-ink/80">“{review.note}”</div>
        </div>
      )}
      <Modal
        open={!!decision}
        onClose={close}
        title={decision === "verified" ? "Confirm document as verified" : "Mark document as suspicious"}
        footer={
          <>
            <Button size="sm" onClick={close}>
              Cancel
            </Button>
            <Button
              size="sm"
              variant={decision === "verified" ? "success" : "danger"}
              loading={busy}
              disabled={!note.trim()}
              onClick={() => void submit()}
            >
              {decision === "verified" ? "Confirm verified" : "Mark suspicious"}
            </Button>
          </>
        }
      >
        <p className="mb-3 text-xs text-muted">
          Your decision overrides the system verdict on the dashboard and is recorded in the audit trail
          {review ? " (it replaces the existing review)" : ""}.
        </p>
        <Field label="Note" required hint="What did you check, and with which source?">
          <Textarea rows={4} value={note} onChange={(e) => setNote(e.target.value)} autoFocus />
        </Field>
        {error && <ErrorBanner error={error} className="mt-2" />}
      </Modal>
    </div>
  );
}
