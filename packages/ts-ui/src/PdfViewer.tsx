"use client";
/**
 * PdfViewer — renders a PDF (or a raster image) page-by-page with pdf.js and draws normalised
 * highlight boxes on top.
 *
 * - Source: ArrayBuffer / Uint8Array, or `{ url, token }` (fetched with `Authorization: Bearer`).
 * - Highlights: `{ page_no (1-based), bbox: [x0,y0,x1,y1] normalised 0-1 (origin top-left), color?, label? }`.
 *   Boxes are positioned in percentages of the rendered page, so they stay aligned at every zoom.
 * - Jump & flash: pass `focus={{ page_no, bbox, nonce }}` (change `nonce` to re-trigger) or use the
 *   imperative handle (`ref.current.flash(page, bbox)` / `goToPage(n)`).
 *
 * pdf.js worker (Next.js-compatible): pdf.js is imported lazily on the client only, and the worker is
 * loaded from `workerSrc` (default `/pdf.worker.min.mjs`). Each app copies the prebuilt worker into its
 * `public/` folder via `packages/ts-ui/scripts/copy-pdf-worker.mjs` (run in predev/prebuild), which avoids
 * pushing the worker through webpack/terser.
 */
import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from "react";
import type { PDFDocumentProxy, PDFPageProxy, RenderTask } from "pdfjs-dist";
import { cn } from "./cn";
import { Spinner } from "./Spinner";

export type PdfBBox = [number, number, number, number];

export interface PdfHighlight {
  id?: string;
  /** 1-based page number in the file */
  page_no: number;
  bbox: PdfBBox;
  /** CSS colour (hex recommended). Default amber. */
  color?: string;
  label?: string;
  /** Render with a thicker outline (e.g. the selected item). */
  active?: boolean;
}

export type PdfSource =
  | ArrayBuffer
  | Uint8Array
  | { url: string; token?: string | null; headers?: Record<string, string> };

export interface PdfFocus {
  page_no: number;
  bbox?: PdfBBox | null;
  /** Change to re-trigger the jump/flash even for the same target. */
  nonce: number | string;
}

export interface PdfViewerHandle {
  goToPage: (page: number) => void;
  flash: (page: number, bbox?: PdfBBox | null) => void;
  getPage: () => number;
  getPageCount: () => number;
}

export interface PdfViewerProps {
  source: PdfSource | null | undefined;
  /** Optional MIME type hint; non-PDF images (jpeg/png/…) are displayed as a single page. */
  mimeType?: string;
  highlights?: PdfHighlight[];
  initialPage?: number;
  focus?: PdfFocus | null;
  onPageChange?: (page: number) => void;
  onHighlightClick?: (h: PdfHighlight) => void;
  /** Initial zoom: a factor (1 = 100%) or "fit" (fit width). Default "fit". */
  initialZoom?: number | "fit";
  /** URL of pdf.worker.min.mjs. Default `/pdf.worker.min.mjs`. */
  workerSrc?: string;
  className?: string;
  toolbarExtra?: ReactNode;
  /** Optional page range hint shown in the toolbar (e.g. the selected document's pages). */
  pageRange?: { from: number; to: number } | null;
}

export const DEFAULT_PDF_WORKER_SRC = "/pdf.worker.min.mjs";

type PdfJsModule = typeof import("pdfjs-dist");
let pdfjsPromise: Promise<PdfJsModule> | null = null;

/** Lazily imports pdf.js on the client and configures its worker once. */
export function loadPdfJs(workerSrc: string = DEFAULT_PDF_WORKER_SRC): Promise<PdfJsModule> {
  if (typeof window === "undefined") return Promise.reject(new Error("pdf.js can only be loaded in the browser"));
  if (!pdfjsPromise) {
    pdfjsPromise = import("pdfjs-dist").then((mod) => {
      if (!mod.GlobalWorkerOptions.workerSrc) mod.GlobalWorkerOptions.workerSrc = workerSrc;
      return mod;
    });
  }
  return pdfjsPromise;
}

type Loaded =
  | { kind: "pdf"; doc: PDFDocumentProxy; pages: number }
  | { kind: "image"; url: string; width: number; height: number };

const ZOOM_STEPS = [0.5, 0.67, 0.75, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2, 2.5, 3];

function isPdfBytes(bytes: Uint8Array): boolean {
  return bytes.length >= 4 && bytes[0] === 0x25 && bytes[1] === 0x50 && bytes[2] === 0x44 && bytes[3] === 0x46; // %PDF
}

function sniffImageMime(bytes: Uint8Array, hint?: string): string {
  if (hint && hint.startsWith("image/")) return hint;
  if (bytes[0] === 0xff && bytes[1] === 0xd8) return "image/jpeg";
  if (bytes[0] === 0x89 && bytes[1] === 0x50) return "image/png";
  if ((bytes[0] === 0x49 && bytes[1] === 0x49) || (bytes[0] === 0x4d && bytes[1] === 0x4d)) return "image/tiff";
  return hint || "application/octet-stream";
}

function withAlpha(color: string, alphaHex: string): string {
  return /^#[0-9a-f]{6}$/i.test(color) ? `${color}${alphaHex}` : color;
}

function boxStyle(bbox: PdfBBox): CSSProperties {
  const clamp = (v: number) => Math.min(1, Math.max(0, Number.isFinite(v) ? v : 0));
  const x0 = clamp(Math.min(bbox[0], bbox[2]));
  const x1 = clamp(Math.max(bbox[0], bbox[2]));
  const y0 = clamp(Math.min(bbox[1], bbox[3]));
  const y1 = clamp(Math.max(bbox[1], bbox[3]));
  return {
    left: `${x0 * 100}%`,
    top: `${y0 * 100}%`,
    width: `${Math.max(x1 - x0, 0.004) * 100}%`,
    height: `${Math.max(y1 - y0, 0.004) * 100}%`,
  };
}

const FLASH_CSS = `
@keyframes te-pdf-flash {
  0% { opacity: 1; box-shadow: 0 0 0 0 rgba(37,99,235,.65); }
  50% { opacity: 1; box-shadow: 0 0 0 10px rgba(37,99,235,0); }
  100% { opacity: 0; box-shadow: 0 0 0 0 rgba(37,99,235,0); }
}
.te-pdf-flash { animation: te-pdf-flash 0.9s ease-out 3; animation-fill-mode: forwards; }
`;

export const PdfViewer = forwardRef<PdfViewerHandle, PdfViewerProps>(function PdfViewer(
  {
    source,
    mimeType,
    highlights = [],
    initialPage = 1,
    focus,
    onPageChange,
    onHighlightClick,
    initialZoom = "fit",
    workerSrc = DEFAULT_PDF_WORKER_SRC,
    className,
    toolbarExtra,
    pageRange,
  },
  ref,
) {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const flashRef = useRef<HTMLDivElement>(null);
  const renderTaskRef = useRef<RenderTask | null>(null);

  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(Math.max(1, initialPage));
  const [zoom, setZoom] = useState<number | "fit">(initialZoom);
  const [containerWidth, setContainerWidth] = useState(0);
  const [baseSize, setBaseSize] = useState<{ w: number; h: number } | null>(null);
  const [cssSize, setCssSize] = useState<{ w: number; h: number } | null>(null);
  const [flash, setFlash] = useState<{ page: number; bbox: PdfBBox | null; nonce: number } | null>(null);
  const [pageInput, setPageInput] = useState(String(Math.max(1, initialPage)));

  const pageCount = loaded ? (loaded.kind === "pdf" ? loaded.pages : 1) : 0;
  const pageRef = useRef(page);
  pageRef.current = page;
  const pageCountRef = useRef(pageCount);
  pageCountRef.current = pageCount;
  const initialPageRef = useRef(initialPage);
  initialPageRef.current = initialPage;
  const onPageChangeRef = useRef(onPageChange);
  onPageChangeRef.current = onPageChange;

  // A page requested before the document finished loading (e.g. evidence jump to another file).
  const pendingPageRef = useRef<number | null>(null);

  const goToPage = useCallback((p: number) => {
    if (!pageCountRef.current) pendingPageRef.current = p;
    const max = pageCountRef.current || p;
    const next = Math.min(Math.max(1, Math.round(p)), Math.max(1, max));
    setPage(next);
    setPageInput(String(next));
    onPageChangeRef.current?.(next);
  }, []);

  const doFlash = useCallback(
    (p: number, bbox?: PdfBBox | null) => {
      goToPage(p);
      setFlash({ page: p, bbox: bbox ?? null, nonce: Date.now() });
    },
    [goToPage],
  );

  useImperativeHandle(
    ref,
    () => ({
      goToPage,
      flash: doFlash,
      getPage: () => pageRef.current,
      getPageCount: () => pageCountRef.current,
    }),
    [goToPage, doFlash],
  );

  // ---- load source
  useEffect(() => {
    let cancelled = false;
    let objectUrl: string | null = null;
    let doc: PDFDocumentProxy | null = null;
    const abort = new AbortController();
    setLoaded(null);
    pageCountRef.current = 0;
    setError(null);
    setBaseSize(null);
    setCssSize(null);
    if (!source) return;

    (async () => {
      setLoading(true);
      try {
        let bytes: Uint8Array;
        let contentType = mimeType;
        if (source instanceof ArrayBuffer) bytes = new Uint8Array(source.slice(0));
        else if (source instanceof Uint8Array) bytes = source.slice();
        else {
          const headers: Record<string, string> = { ...(source.headers ?? {}) };
          if (source.token) headers.Authorization = `Bearer ${source.token}`;
          const res = await fetch(source.url, { headers, signal: abort.signal });
          if (!res.ok) throw new Error(`Failed to load document (${res.status})`);
          contentType = contentType ?? res.headers.get("content-type") ?? undefined;
          bytes = new Uint8Array(await res.arrayBuffer());
        }
        if (cancelled) return;

        const treatAsPdf = isPdfBytes(bytes) || (!!contentType && contentType.includes("pdf"));
        if (treatAsPdf) {
          const pdfjs = await loadPdfJs(workerSrc);
          // pdf.js transfers the buffer to the worker — always pass a private copy.
          doc = await pdfjs.getDocument({ data: bytes }).promise;
          if (cancelled) {
            void doc.destroy();
            return;
          }
          setLoaded({ kind: "pdf", doc, pages: doc.numPages });
          const wanted = pendingPageRef.current ?? initialPageRef.current;
          pendingPageRef.current = null;
          const start = Math.min(Math.max(1, wanted), doc.numPages);
          setPage(start);
          setPageInput(String(start));
        } else {
          const blob = new Blob([bytes as BlobPart], { type: sniffImageMime(bytes, contentType) });
          objectUrl = URL.createObjectURL(blob);
          const dims = await new Promise<{ w: number; h: number }>((resolve, reject) => {
            const img = new Image();
            img.onload = () => resolve({ w: img.naturalWidth, h: img.naturalHeight });
            img.onerror = () => reject(new Error("This file type cannot be previewed in the browser"));
            img.src = objectUrl as string;
          });
          if (cancelled) return;
          setLoaded({ kind: "image", url: objectUrl, width: dims.w, height: dims.h });
          setBaseSize(dims);
          setPage(1);
          setPageInput("1");
        }
      } catch (e) {
        if (!cancelled && (e as Error)?.name !== "AbortError") setError((e as Error)?.message ?? String(e));
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
      abort.abort();
      renderTaskRef.current?.cancel();
      if (doc) void doc.destroy();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [source, mimeType, workerSrc]);

  // ---- observe container width (fit-width zoom)
  useEffect(() => {
    const el = containerRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver((entries) => {
      const w = entries[0]?.contentRect.width ?? 0;
      setContainerWidth(Math.floor(w));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const scale =
    zoom === "fit"
      ? baseSize && containerWidth
        ? Math.max(0.2, (containerWidth - 32) / baseSize.w)
        : 1
      : zoom;

  // ---- render pdf page
  useEffect(() => {
    if (!loaded || loaded.kind !== "pdf") return;
    let cancelled = false;
    let pdfPage: PDFPageProxy | null = null;
    (async () => {
      try {
        pdfPage = await loaded.doc.getPage(Math.min(page, loaded.pages));
        if (cancelled) return;
        const base = pdfPage.getViewport({ scale: 1 });
        setBaseSize((prev) => (prev && prev.w === base.width && prev.h === base.height ? prev : { w: base.width, h: base.height }));
        const effScale =
          zoom === "fit" ? (containerWidth ? Math.max(0.2, (containerWidth - 32) / base.width) : 1) : zoom;
        const dpr = Math.min(window.devicePixelRatio || 1, 3);
        const viewport = pdfPage.getViewport({ scale: effScale * dpr });
        const canvas = canvasRef.current;
        if (!canvas) return;
        const ctx = canvas.getContext("2d");
        if (!ctx) return;
        renderTaskRef.current?.cancel();
        canvas.width = Math.floor(viewport.width);
        canvas.height = Math.floor(viewport.height);
        const w = viewport.width / dpr;
        const h = viewport.height / dpr;
        canvas.style.width = `${w}px`;
        canvas.style.height = `${h}px`;
        setCssSize({ w, h });
        const task = pdfPage.render({ canvas, canvasContext: ctx, viewport });
        renderTaskRef.current = task;
        await task.promise;
      } catch (e) {
        const name = (e as Error)?.name;
        if (!cancelled && name !== "RenderingCancelledException") setError((e as Error)?.message ?? String(e));
      }
    })();
    return () => {
      cancelled = true;
      renderTaskRef.current?.cancel();
      pdfPage?.cleanup();
    };
  }, [loaded, page, zoom, containerWidth]);

  // ---- image sizing
  useEffect(() => {
    if (!loaded || loaded.kind !== "image") return;
    setCssSize({ w: loaded.width * scale, h: loaded.height * scale });
  }, [loaded, scale]);

  // ---- external focus prop
  useEffect(() => {
    if (!focus) return;
    doFlash(focus.page_no, focus.bbox ?? null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focus?.nonce]);

  // ---- clamp page when count changes (and re-apply pending focus after load)
  useEffect(() => {
    if (pageCount && page > pageCount) goToPage(pageCount);
  }, [pageCount, page, goToPage]);

  // ---- scroll flashed box into view
  useEffect(() => {
    if (!flash || flash.page !== page || !cssSize) return;
    const t = window.setTimeout(() => {
      flashRef.current?.scrollIntoView({ block: "center", inline: "center", behavior: "smooth" });
    }, 50);
    return () => window.clearTimeout(t);
  }, [flash, page, cssSize]);

  const zoomStep = (dir: 1 | -1) => {
    const current = scale;
    const next =
      dir > 0 ? ZOOM_STEPS.find((z) => z > current + 0.01) ?? ZOOM_STEPS[ZOOM_STEPS.length - 1] : [...ZOOM_STEPS].reverse().find((z) => z < current - 0.01) ?? ZOOM_STEPS[0];
    setZoom(next);
  };

  const pageHighlights = highlights.filter((h) => h.page_no === page && Array.isArray(h.bbox) && h.bbox.length === 4);

  return (
    <div className={cn("flex h-full min-h-0 flex-col bg-[radial-gradient(ellipse_at_top,rgb(var(--raised)/0.6),rgb(var(--void)/0.4))]", className)}>
      <style>{FLASH_CSS}</style>
      {/* toolbar */}
      <div className="flex flex-wrap items-center gap-2 border-b border-line/10 bg-haze/[0.03] px-3 py-2 text-xs text-muted backdrop-blur">
        <div className="flex items-center gap-1">
          <ToolbarButton onClick={() => goToPage(page - 1)} disabled={!loaded || page <= 1} title="Previous page">
            ‹
          </ToolbarButton>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const n = parseInt(pageInput, 10);
              if (!Number.isNaN(n)) goToPage(n);
            }}
            className="flex items-center gap-1"
          >
            <input
              value={pageInput}
              onChange={(e) => setPageInput(e.target.value)}
              onBlur={() => setPageInput(String(page))}
              className="h-7 w-11 rounded-lg border border-line/15 bg-haze/[0.05] px-1 text-center font-mono text-xs text-ink focus:border-accent/60 focus:outline-none"
              aria-label="Page number"
            />
            <span className="font-mono text-faint">/ {pageCount || "–"}</span>
          </form>
          <ToolbarButton
            onClick={() => goToPage(page + 1)}
            disabled={!loaded || page >= pageCount}
            title="Next page"
          >
            ›
          </ToolbarButton>
        </div>
        <div className="mx-1 h-4 w-px bg-line/15" />
        <div className="flex items-center gap-1">
          <ToolbarButton onClick={() => zoomStep(-1)} disabled={!loaded} title="Zoom out">
            −
          </ToolbarButton>
          <span className="w-11 text-center font-mono tabular-nums text-ink">{Math.round(scale * 100)}%</span>
          <ToolbarButton onClick={() => zoomStep(1)} disabled={!loaded} title="Zoom in">
            +
          </ToolbarButton>
          <ToolbarButton onClick={() => setZoom("fit")} disabled={!loaded} active={zoom === "fit"} title="Fit width">
            Fit
          </ToolbarButton>
          <ToolbarButton onClick={() => setZoom(1)} disabled={!loaded} active={zoom === 1} title="Actual size">
            1:1
          </ToolbarButton>
        </div>
        {pageRange && (
          <span className="ml-1 text-faint">
            Document pages {pageRange.from}–{pageRange.to}
          </span>
        )}
        <div className="ml-auto flex items-center gap-2">{toolbarExtra}</div>
      </div>

      {/* page */}
      <div ref={containerRef} className="relative min-h-0 flex-1 overflow-auto">
        {!source && (
          <div className="flex h-full items-center justify-center text-xs text-faint">No document selected</div>
        )}
        {loading && (
          <div className="absolute inset-0 z-10 flex items-center justify-center bg-void/50 backdrop-blur-sm">
            <Spinner label="Loading document…" />
          </div>
        )}
        {error && (
          <div className="m-4 rounded-xl border border-bad/30 bg-bad/10 px-3 py-2 text-xs text-bad">{error}</div>
        )}
        {loaded && (
          <div className="flex min-w-fit justify-center p-4">
            <div
              className="relative bg-white shadow-[0_30px_80px_-30px_rgb(0_0_0/0.9),0_0_0_1px_rgb(255_255_255/0.08)]"
              style={cssSize ? { width: cssSize.w, height: cssSize.h } : undefined}
            >
              {loaded.kind === "pdf" ? (
                <canvas ref={canvasRef} className="block" />
              ) : (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={loaded.url}
                  alt="Document"
                  className="block select-none"
                  style={cssSize ? { width: cssSize.w, height: cssSize.h } : undefined}
                  draggable={false}
                />
              )}
              {/* overlay */}
              <div className="pointer-events-none absolute inset-0">
                {pageHighlights.map((h, i) => {
                  const color = h.color ?? "#d97706";
                  return (
                    <div
                      key={h.id ?? `${i}-${h.bbox.join(",")}`}
                      title={h.label}
                      onClick={() => onHighlightClick?.(h)}
                      className={cn(
                        "group absolute rounded-[2px]",
                        onHighlightClick ? "pointer-events-auto cursor-pointer" : "pointer-events-auto",
                      )}
                      style={{
                        ...boxStyle(h.bbox),
                        border: `${h.active ? 2.5 : 1.5}px solid ${color}`,
                        backgroundColor: withAlpha(color, h.active ? "33" : "1f"),
                      }}
                    >
                      {h.label && (
                        <span
                          className={cn(
                            "absolute -top-4 left-0 max-w-[240px] truncate rounded-sm px-1 text-[10px] font-medium leading-4 text-white",
                            h.active ? "block" : "hidden group-hover:block",
                          )}
                          style={{ backgroundColor: color }}
                        >
                          {h.label}
                        </span>
                      )}
                    </div>
                  );
                })}
                {flash && flash.page === page && (
                  <div
                    key={flash.nonce}
                    ref={flashRef}
                    className="te-pdf-flash absolute rounded-sm"
                    style={
                      flash.bbox
                        ? { ...boxStyle(flash.bbox), border: "3px solid #2563eb", backgroundColor: "rgba(37,99,235,.18)" }
                        : { left: 0, top: 0, width: "100%", height: "100%", border: "3px solid #2563eb" }
                    }
                  />
                )}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
});

function ToolbarButton({
  children,
  onClick,
  disabled,
  title,
  active,
}: {
  children: ReactNode;
  onClick: () => void;
  disabled?: boolean;
  title?: string;
  active?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      title={title}
      aria-label={title}
      className={cn(
        "flex h-7 min-w-7 items-center justify-center rounded-lg border px-2 text-xs font-medium transition-colors",
        active ? "border-accent/40 bg-accent/15 text-accent" : "border-line/15 bg-haze/[0.04] text-ink hover:bg-haze/[0.08]",
        "disabled:cursor-not-allowed disabled:opacity-40",
      )}
    >
      {children}
    </button>
  );
}
