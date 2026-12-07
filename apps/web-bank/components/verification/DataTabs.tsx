"use client";
import { useState, type ReactNode } from "react";
import type { ExtractedValue, OcrPage, VerificationDocDetail } from "@tradeeagle/api-client";
import { Badge, Button, EmptyState, TBody, TD, TH, THead, TR, Table, cn, fmtBytes, fmtDateTime, fmtPct, fmtValue } from "@tradeeagle/ui";
import { OCR_LOW_CONFIDENCE } from "./shared";
import type { ViewerJump } from "./ChecksTab";

function confClass(c: number): string {
  return c >= 0.9 ? "text-ok" : c >= OCR_LOW_CONFIDENCE ? "text-warn" : "font-semibold text-bad";
}

// ------------------------------------------------------------------ extracted data

export function ExtractedTab({
  fields,
  selectedName,
  onSelect,
  onJump,
}: {
  fields: ExtractedValue[];
  selectedName: string | null;
  onSelect: (name: string) => void;
  onJump: (t: ViewerJump) => void;
}) {
  const [onlyReview, setOnlyReview] = useState(false);
  if (!fields.length) return <EmptyState title="No extracted data" description="Nothing was extracted from this document." />;
  const reviewCount = fields.filter((f) => f.needs_review).length;
  const rows = onlyReview ? fields.filter((f) => f.needs_review) : fields;
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center gap-2 border-b border-line/10 px-3 py-1.5 text-xs text-muted">
        {fields.length} fields · <span className={reviewCount ? "font-medium text-warn" : ""}>{reviewCount} need review</span>
        <label className="ml-auto flex items-center gap-1.5 text-muted">
          <input type="checkbox" checked={onlyReview} onChange={(e) => setOnlyReview(e.target.checked)} />
          Needs review only
        </label>
      </div>
      <div className="pane-scroll min-h-0 flex-1 overflow-y-auto">
        <Table>
          <THead>
            <tr>
              <TH>Field</TH>
              <TH>Raw</TH>
              <TH>Value</TH>
              <TH className="text-right">Conf.</TH>
            </tr>
          </THead>
          <TBody>
            {rows.map((f) => {
              const selected = f.name === selectedName;
              const value = fmtValue(f.value);
              return (
                <TR
                  key={f.name}
                  interactive
                  selected={selected}
                  className={cn(f.needs_review && !selected && "bg-warn/10")}
                  onClick={() => {
                    onSelect(f.name);
                    if (f.page_no) onJump({ page_no: f.page_no, bbox: f.bbox });
                  }}
                >
                  <TD className="align-top">
                    <div className="font-medium text-ink">{f.label}</div>
                    <div className="font-mono text-[10px] text-faint">{f.name}</div>
                    <div className="mt-0.5 flex gap-1">
                      {f.needs_review && <Badge tone="amber">Review</Badge>}
                      {f.page_no && <span className="text-[10px] text-accent">p.{f.page_no} ↗</span>}
                    </div>
                  </TD>
                  <TD className="max-w-[140px] break-words align-top text-[11px] italic text-muted">{f.raw ?? "—"}</TD>
                  <TD className="max-w-[160px] break-words align-top font-medium text-ink">
                    {value.length > 200 ? `${value.slice(0, 200)}…` : value}
                  </TD>
                  <TD className={cn("whitespace-nowrap text-right align-top tabular-nums", confClass(f.confidence))}>
                    <div title="Extraction confidence">{fmtPct(f.confidence, 0)}</div>
                    <div className="text-[10px] font-normal text-faint" title="Grounding score (value found on the page)">
                      gr. {fmtPct(f.grounding_score, 0)}
                    </div>
                  </TD>
                </TR>
              );
            })}
          </TBody>
        </Table>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ OCR text

export function OcrTab({ pages, onJump }: { pages: OcrPage[]; onJump: (t: ViewerJump) => void }) {
  const [copied, setCopied] = useState(false);
  const [onlyLow, setOnlyLow] = useState(false);
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  if (!pages.length) return <EmptyState title="No OCR text" description="No text was read from this document." />;

  const allText = pages.map((p) => `--- Page ${p.page_no} ---\n${p.lines.map((l) => l.text).join("\n")}`).join("\n\n");
  const lowCount = pages.reduce((n, p) => n + p.lines.filter((l) => l.confidence < OCR_LOW_CONFIDENCE).length, 0);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(allText);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center gap-2 border-b border-line/10 px-3 py-1.5 text-xs text-muted">
        <span>
          {pages.length} page{pages.length === 1 ? "" : "s"} ·{" "}
          <span className={lowCount ? "font-medium text-bad" : ""}>
            {lowCount} low-confidence line{lowCount === 1 ? "" : "s"}
          </span>
        </span>
        <label className="flex items-center gap-1.5 text-muted">
          <input type="checkbox" checked={onlyLow} onChange={(e) => setOnlyLow(e.target.checked)} />
          Low only
        </label>
        <Button size="xs" className="ml-auto" onClick={() => void copy()}>
          {copied ? "Copied" : "Copy all text"}
        </Button>
      </div>
      <div className="pane-scroll min-h-0 flex-1 overflow-y-auto">
        {pages.map((p) => {
          const lines = onlyLow ? p.lines.filter((l) => l.confidence < OCR_LOW_CONFIDENCE) : p.lines;
          return (
            <section key={p.page_no} className="border-b border-line/10">
              <div className="sticky top-0 z-[1] flex flex-wrap items-center gap-2 bg-haze/[0.03] px-3 py-1.5 text-[11px] text-muted">
                <button
                  type="button"
                  className="font-semibold text-accent hover:underline"
                  onClick={() => onJump({ page_no: p.page_no, bbox: null })}
                >
                  Page {p.page_no}
                </button>
                <Badge tone={p.text_source === "scanned" ? "amber" : "neutral"}>{p.text_source === "scanned" ? "Scanned (OCR)" : "Native text"}</Badge>
                <span>{p.engine}</span>
                <span className={confClass(p.mean_confidence)}>mean {fmtPct(p.mean_confidence, 0)}</span>
              </div>
              <ul className="font-mono text-[11px]">
                {lines.length === 0 && <li className="px-3 py-1 text-faint">—</li>}
                {lines.map((l) => {
                  const low = l.confidence < OCR_LOW_CONFIDENCE;
                  const k = `${p.page_no}:${l.key}`;
                  return (
                    <li
                      key={k}
                      onClick={() => {
                        setSelectedKey(k);
                        onJump({ page_no: p.page_no, bbox: l.bbox });
                      }}
                      className={cn(
                        "flex cursor-pointer gap-2 px-3 py-0.5 hover:bg-accent/10",
                        low && "bg-bad/10",
                        selectedKey === k && "bg-accent/15",
                      )}
                      title={`Confidence ${fmtPct(l.confidence)}`}
                    >
                      <span className="w-14 shrink-0 truncate text-faint">{l.key}</span>
                      <span className={cn("min-w-0 flex-1 whitespace-pre-wrap break-words", low ? "text-bad" : "text-ink")}>
                        {l.text}
                      </span>
                      <span className={cn("w-9 shrink-0 text-right tabular-nums", confClass(l.confidence))}>
                        {Math.round(l.confidence * 100)}
                      </span>
                    </li>
                  );
                })}
              </ul>
            </section>
          );
        })}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ file info

export function FileInfoTab({ doc }: { doc: VerificationDocDetail }) {
  const fi = doc.file_info;
  const modifiedDiffers = !!fi.created && !!fi.modified && fi.created !== fi.modified;
  const incremental = fi.incremental_updates > 0;
  const signals: string[] = [];
  if (incremental)
    signals.push(
      `The PDF was saved ${fi.incremental_updates} more time${fi.incremental_updates === 1 ? "" : "s"} after it was first written (incremental updates) — content may have been edited.`,
    );
  if (modifiedDiffers) signals.push("Modification date differs from creation date — the file was changed after creation.");

  const row = (label: string, value: ReactNode, warn = false) => (
    <tr className={cn(warn && "bg-warn/10")}>
      <th className="w-40 whitespace-nowrap px-3 py-1.5 text-left align-top text-[11px] font-medium text-muted">{label}</th>
      <td className={cn("px-3 py-1.5 align-top text-xs", warn ? "font-semibold text-warn" : "text-ink")}>{value}</td>
    </tr>
  );

  return (
    <div className="pane-scroll h-full overflow-y-auto">
      {signals.length > 0 ? (
        <div className="m-3 rounded border border-warn/30 bg-warn/10 px-3 py-2 text-xs text-warn">
          <div className="mb-1 font-semibold">Possible tampering signals</div>
          <ul className="list-disc space-y-0.5 pl-4">
            {signals.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ul>
          <div className="mt-1 text-[11px] text-warn">
            These are indicators, not proof — many legitimate tools (e.g. digital signing, form filling) also cause them.
          </div>
        </div>
      ) : (
        <div className="m-3 rounded border border-ok/25 bg-ok/10 px-3 py-2 text-xs text-ok">
          No file-level tampering signals (no incremental updates; modification date equals creation date or is absent).
        </div>
      )}
      <table className="w-full border-t border-line/10">
        <tbody className="divide-y divide-line/[0.07]">
          {row("File name", doc.filename)}
          {row("Pages in file", `${doc.file_page_count} (this document: ${doc.page_from}–${doc.page_to})`)}
          {row("MIME type", fi.mime)}
          {row("Size", fmtBytes(fi.size_bytes))}
          {row("SHA-256", <span className="break-all font-mono text-[11px]">{fi.sha256}</span>)}
          {row("Producer", fi.producer ?? "—")}
          {row("Creator", fi.creator ?? "—")}
          {row("Created", fi.created ? fmtDateTime(fi.created) : "—", modifiedDiffers)}
          {row("Modified", fi.modified ? fmtDateTime(fi.modified) : "—", modifiedDiffers)}
          {row("Incremental updates", fi.incremental_updates, incremental)}
          {row("Text source", fi.text_source === "native" ? "Native text layer" : fi.text_source === "scanned" ? "Scanned (OCR)" : "Mixed")}
          {row("OCR engine", fi.ocr_engine)}
          {row("OCR confidence", <span className={confClass(fi.ocr_confidence)}>{fmtPct(fi.ocr_confidence)}</span>, fi.ocr_confidence < OCR_LOW_CONFIDENCE)}
          {row("Classification", `${doc.doc_type_label} (${fmtPct(doc.doc_type_confidence, 0)})`, doc.doc_type_confidence < 0.7)}
          {row("Extraction", doc.extraction ? `${doc.extraction.provider} · ${doc.extraction.model}` : "—")}
          {row("Uploaded", fmtDateTime(doc.uploaded_at))}
          {row("Verified", fmtDateTime(doc.verified_at))}
        </tbody>
      </table>
    </div>
  );
}
