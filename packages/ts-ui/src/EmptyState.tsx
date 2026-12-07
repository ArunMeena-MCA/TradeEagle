import type { ReactNode } from "react";
import { cn } from "./cn";

export function EmptyState({
  title,
  description,
  action,
  className,
}: {
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-center justify-center gap-2 px-6 py-12 text-center", className)}>
      <div className="relative mb-1 flex h-12 w-12 items-center justify-center rounded-2xl border border-line/15 bg-haze/[0.04] text-faint">
        <span className="absolute inset-0 rounded-2xl bg-accent/10 blur-xl" aria-hidden="true" />
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
          <path d="M4 7h16M4 12h16M4 17h10" strokeLinecap="round" />
        </svg>
      </div>
      <p className="font-display text-sm font-medium text-ink">{title}</p>
      {description && <div className="max-w-md text-xs leading-5 text-muted">{description}</div>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function ErrorBanner({
  error,
  className,
  onRetry,
}: {
  error: unknown;
  className?: string;
  onRetry?: () => void;
}) {
  if (!error) return null;
  const message =
    error instanceof Error ? error.message : typeof error === "string" ? error : "Something went wrong";
  const code = (error as { code?: unknown } | null)?.code;
  const showCode = typeof code === "string" && !code.startsWith("http_");
  return (
    <div
      className={cn(
        "flex items-start justify-between gap-3 rounded-xl border border-bad/30 bg-bad/10 px-3.5 py-2.5 text-xs text-bad",
        className,
      )}
      role="alert"
    >
      <div>
        <span className="font-semibold text-bad">Error{showCode ? ` (${code})` : ""}: </span>
        {message}
      </div>
      {onRetry && (
        <button type="button" onClick={onRetry} className="shrink-0 font-medium text-bad underline-offset-2 hover:underline">
          Retry
        </button>
      )}
    </div>
  );
}
