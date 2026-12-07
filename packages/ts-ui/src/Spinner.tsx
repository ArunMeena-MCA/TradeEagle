import { cn } from "./cn";

export function Spinner({ className, size = 16, label }: { className?: string; size?: number; label?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2 text-accent", className)} role="status">
      <svg className="animate-spin" width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="2.5" className="opacity-15" />
        <path d="M22 12a10 10 0 0 0-10-10" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
      </svg>
      {label ? <span className="text-sm text-muted">{label}</span> : <span className="sr-only">Loading</span>}
    </span>
  );
}

export function PageSpinner({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex h-64 w-full items-center justify-center">
      <Spinner size={22} label={label} />
    </div>
  );
}
