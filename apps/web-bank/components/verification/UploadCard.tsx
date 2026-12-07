"use client";
import { useRef, useState, type DragEvent } from "react";
import { AnimatePresence, motion } from "motion/react";
import { CheckCircle2, CloudUpload, FileText, FolderPlus, TriangleExclamationPoint, X } from "lucide-react";
import { errorMessage, type VerificationPack, type VerificationUploadResponse } from "@tradeeagle/api-client";
import { Button, ErrorBanner, Field, Input, Select, cn, fmtBytes } from "@tradeeagle/ui";
import { useAuth } from "@/lib/auth-context";

const NEW_PACK = "__new__";
const ACCEPT = ".pdf,.jpg,.jpeg,.png,.tif,.tiff,.zip,.txt,application/pdf,image/*,application/zip,text/plain";

/** The upload "portal": drop a deal's documents, pick or name a pack, send them into the pipeline. */
export function UploadCard({
  packs,
  onUploaded,
  className,
}: {
  packs: VerificationPack[];
  onUploaded: (res: VerificationUploadResponse) => void;
  className?: string;
}) {
  const { api } = useAuth();
  const inputRef = useRef<HTMLInputElement>(null);
  const [packChoice, setPackChoice] = useState<string>(NEW_PACK);
  const [packName, setPackName] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [rejected, setRejected] = useState<VerificationUploadResponse["rejected"]>([]);
  const [lastResult, setLastResult] = useState<string | null>(null);

  const add = (fs: File[]) => {
    if (!fs.length) return;
    setLastResult(null);
    setFiles((prev) => [...prev, ...fs]);
  };

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setOver(false);
    if (!busy) add(Array.from(e.dataTransfer.files ?? []));
  };

  const upload = async () => {
    if (!files.length) return;
    setBusy(true);
    setError(null);
    setRejected([]);
    setLastResult(null);
    setProgress(0);
    try {
      const res = await api.uploadVerificationDocuments(
        files,
        packChoice === NEW_PACK ? { pack_name: packName.trim() || null } : { pack_id: packChoice },
        { onProgress: setProgress },
      );
      setRejected(res.rejected ?? []);
      setFiles([]);
      setPackName("");
      setPackChoice(res.pack.id);
      setLastResult(
        `${res.documents.length} document${res.documents.length === 1 ? "" : "s"} sent to the pipeline in “${res.pack.name}”` +
          (res.rejected?.length ? ` · ${res.rejected.length} rejected` : ""),
      );
      onUploaded(res);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
      setProgress(null);
    }
  };

  const totalBytes = files.reduce((n, f) => n + f.size, 0);

  return (
    <section className={cn("glass-strong edge-glow flex flex-col p-5", className)}>
      <div className="mb-4 flex items-start justify-between gap-3">
        <div>
          <div className="eyebrow">Intake</div>
          <h2 className="mt-1 font-display text-lg font-semibold tracking-tight text-ink">Upload portal</h2>
          <p className="mt-0.5 text-xs text-muted">One pack per trade deal — cross-checks run within a pack.</p>
        </div>
        <span className="flex h-9 w-9 items-center justify-center rounded-xl border border-accent/30 bg-accent/10 text-accent">
          <FolderPlus size={17} />
        </span>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Field label="Pack">
          <Select value={packChoice} onChange={(e) => setPackChoice(e.target.value)} disabled={busy}>
            <option value={NEW_PACK}>+ New pack</option>
            {packs.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.counts.documents})
              </option>
            ))}
          </Select>
        </Field>
        {packChoice === NEW_PACK && (
          <Field label="Pack name">
            <Input value={packName} onChange={(e) => setPackName(e.target.value)} placeholder="e.g. LC 0123/24 – shipment 2" disabled={busy} />
          </Field>
        )}
      </div>

      {/* ---- drop portal */}
      <div
        role="button"
        tabIndex={0}
        aria-label="Add files to upload"
        onClick={() => !busy && inputRef.current?.click()}
        onKeyDown={(e) => {
          if ((e.key === "Enter" || e.key === " ") && !busy) {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
        onDragOver={(e) => {
          e.preventDefault();
          if (!busy) setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
        className={cn(
          "group relative mt-4 flex cursor-pointer flex-col items-center justify-center overflow-hidden rounded-2xl border border-dashed px-6 py-7 text-center outline-none transition-all duration-300",
          "focus-visible:border-accent focus-visible:shadow-glow",
          over ? "scale-[1.01] border-accent bg-accent/10 shadow-glow" : "border-line/25 bg-haze/[0.02] hover:border-accent/50 hover:bg-haze/[0.04]",
          busy && "cursor-progress",
        )}
      >
        {/* concentric "portal" rings */}
        <span aria-hidden="true" className="pointer-events-none absolute inset-0 flex items-center justify-center">
          {[0, 1, 2].map((i) => (
            <span
              key={i}
              className={cn(
                "absolute rounded-full border border-accent/20 transition-all duration-500",
                over ? "opacity-100" : "opacity-40 group-hover:opacity-70",
              )}
              style={{ width: 90 + i * 70, height: 90 + i * 70, animation: `float-y ${5 + i}s ease-in-out ${i * 0.4}s infinite` }}
            />
          ))}
        </span>
        <motion.span
          animate={over ? { y: -4, scale: 1.08 } : { y: 0, scale: 1 }}
          transition={{ type: "spring", stiffness: 300, damping: 18 }}
          className="relative mb-2 flex h-12 w-12 items-center justify-center rounded-2xl border border-accent/40 bg-panel/80 text-accent shadow-glow"
        >
          <CloudUpload size={22} strokeWidth={1.7} />
        </motion.span>
        <p className="relative text-sm font-medium text-ink">{over ? "Release to add" : "Drop documents or click to browse"}</p>
        <p className="relative mt-0.5 text-[11px] text-muted">PDF · JPEG · PNG · TIFF · ZIP · TXT (MT700) — multi-document PDFs are split automatically</p>
        <input
          ref={inputRef}
          type="file"
          className="hidden"
          accept={ACCEPT}
          multiple
          onChange={(e) => {
            add(Array.from(e.target.files ?? []));
            e.target.value = "";
          }}
        />
      </div>

      {/* ---- staged files */}
      <AnimatePresence initial={false}>
        {files.length > 0 && (
          <motion.ul
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            className="mt-3 max-h-40 space-y-1 overflow-y-auto pr-1"
          >
            <AnimatePresence initial={false}>
              {files.map((f, i) => (
                <motion.li
                  key={`${f.name}-${f.size}-${i}`}
                  layout
                  initial={{ opacity: 0, x: -8 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: 8 }}
                  className="flex items-center gap-2 rounded-lg border border-line/10 bg-haze/[0.03] px-2.5 py-1.5 text-xs"
                >
                  <FileText size={13} className="shrink-0 text-accent" />
                  <span className="min-w-0 flex-1 truncate text-ink" title={f.name}>
                    {f.name}
                  </span>
                  <span className="shrink-0 font-mono text-[10px] text-faint">{fmtBytes(f.size)}</span>
                  {!busy && (
                    <button
                      type="button"
                      onClick={() => setFiles((prev) => prev.filter((_, j) => j !== i))}
                      className="rounded p-0.5 text-faint transition-colors hover:bg-haze/[0.08] hover:text-bad"
                      aria-label={`Remove ${f.name}`}
                    >
                      <X size={12} />
                    </button>
                  )}
                </motion.li>
              ))}
            </AnimatePresence>
          </motion.ul>
        )}
      </AnimatePresence>

      {/* ---- upload progress */}
      {progress !== null && (
        <div className="mt-3">
          <div className="h-1 overflow-hidden rounded-full bg-haze/[0.06]">
            <motion.div
              className="h-full rounded-full bg-accent-gradient"
              initial={{ width: 0 }}
              animate={{ width: `${Math.round(progress * 100)}%` }}
              transition={{ ease: "easeOut" }}
            />
          </div>
          <div className="mt-1 text-right font-mono text-[10px] text-muted">Uploading {Math.round(progress * 100)}%</div>
        </div>
      )}

      <div className="mt-4 flex items-center gap-3">
        <Button variant="primary" disabled={!files.length} loading={busy} onClick={() => void upload()} className="flex-1">
          Upload &amp; verify
          {files.length > 0 && (
            <span className="rounded-full bg-void/20 px-1.5 font-mono text-[10px]">
              {files.length} · {fmtBytes(totalBytes)}
            </span>
          )}
        </Button>
      </div>

      <AnimatePresence>
        {lastResult && !busy && (
          <motion.div
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            className="mt-3 flex items-start gap-2 rounded-xl border border-ok/30 bg-ok/10 px-3 py-2 text-xs text-ok"
          >
            <CheckCircle2 size={14} className="mt-px shrink-0" /> {lastResult}
          </motion.div>
        )}
      </AnimatePresence>
      {error && <ErrorBanner error={error} className="mt-3" />}
      {rejected.length > 0 && (
        <div className="mt-3 rounded-xl border border-warn/30 bg-warn/10 px-3 py-2 text-xs text-warn">
          <div className="mb-1 flex items-center gap-1.5 font-semibold">
            <TriangleExclamationPoint size={13} /> Rejected files
          </div>
          <ul className="space-y-0.5 text-ink/80">
            {rejected.map((r, i) => (
              <li key={`${r.filename}-${i}`}>
                <span className="font-medium">{r.filename}</span> — {r.reason}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
