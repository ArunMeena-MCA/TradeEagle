"use client";
import { useRef, useState, type DragEvent } from "react";
import { cn } from "./cn";
import { fmtBytes } from "./format";

export const DEFAULT_ACCEPT = ".pdf,.jpg,.jpeg,.png,.tif,.tiff,.zip,application/pdf,image/jpeg,image/png,image/tiff,application/zip,.txt,text/plain";

/** Drag-and-drop + click-to-browse file picker. Emits the selected files; does not upload. */
export function FileDropzone({
  onFiles,
  accept = DEFAULT_ACCEPT,
  multiple = true,
  disabled,
  className,
  hint = "PDF, JPEG, PNG, TIFF, ZIP or TXT (MT700)",
}: {
  onFiles: (files: File[]) => void;
  accept?: string;
  multiple?: boolean;
  disabled?: boolean;
  className?: string;
  hint?: string;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setOver(false);
    if (disabled) return;
    const files = Array.from(e.dataTransfer.files ?? []);
    if (files.length) onFiles(multiple ? files : files.slice(0, 1));
  };

  return (
    <div
      role="button"
      tabIndex={0}
      onClick={() => !disabled && inputRef.current?.click()}
      onKeyDown={(e) => {
        if ((e.key === "Enter" || e.key === " ") && !disabled) inputRef.current?.click();
      }}
      onDragOver={(e) => {
        e.preventDefault();
        if (!disabled) setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={handleDrop}
      className={cn(
        "flex cursor-pointer flex-col items-center justify-center gap-1 rounded-2xl border border-dashed px-6 py-8 text-center transition-all",
        over ? "border-accent bg-accent/10 shadow-glow" : "border-line/25 bg-haze/[0.02] hover:border-accent/50 hover:bg-haze/[0.04]",
        disabled && "cursor-not-allowed opacity-60",
        className,
      )}
    >
      <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" className="text-accent">
        <path d="M12 16V4m0 0l-4 4m4-4l4 4M4 16v3a1 1 0 001 1h14a1 1 0 001-1v-3" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <p className="text-sm font-medium text-ink">Drop files here or click to browse</p>
      <p className="text-xs text-muted">{hint}</p>
      <input
        ref={inputRef}
        type="file"
        className="hidden"
        accept={accept}
        multiple={multiple}
        onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          if (files.length) onFiles(files);
          e.target.value = "";
        }}
      />
    </div>
  );
}

export function FileList({
  files,
  onRemove,
}: {
  files: File[];
  onRemove?: (index: number) => void;
}) {
  if (!files.length) return null;
  return (
    <ul className="divide-y divide-line/10 rounded-xl border border-line/10 bg-haze/[0.03] text-xs">
      {files.map((f, i) => (
        <li key={`${f.name}-${i}`} className="flex items-center justify-between gap-3 px-3 py-1.5">
          <span className="truncate font-medium text-ink">{f.name}</span>
          <span className="flex shrink-0 items-center gap-3 font-mono text-faint">
            {fmtBytes(f.size)}
            {onRemove && (
              <button type="button" className="text-faint hover:text-bad" onClick={() => onRemove(i)}>
                Remove
              </button>
            )}
          </span>
        </li>
      ))}
    </ul>
  );
}
