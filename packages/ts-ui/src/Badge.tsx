import type { ReactNode } from "react";
import { cn } from "./cn";
import { humanize } from "./format";

export type BadgeTone =
  | "neutral"
  | "blue"
  | "indigo"
  | "green"
  | "amber"
  | "orange"
  | "red"
  | "purple"
  | "solidRed";

const tones: Record<BadgeTone, string> = {
  neutral: "bg-haze/[0.05] text-muted ring-line/20",
  blue: "bg-accent/10 text-accent ring-accent/30",
  indigo: "bg-accent2/15 text-accent2 ring-accent2/35",
  green: "bg-ok/10 text-ok ring-ok/30",
  amber: "bg-warn/10 text-warn ring-warn/30",
  orange: "bg-orange-400/10 text-orange-300 ring-orange-400/30",
  red: "bg-bad/10 text-bad ring-bad/30",
  purple: "bg-manual/10 text-manual ring-manual/30",
  solidRed: "bg-bad/90 text-void ring-bad",
};

export function Badge({
  tone = "neutral",
  className,
  children,
  title,
}: {
  tone?: BadgeTone;
  className?: string;
  children: ReactNode;
  title?: string;
}) {
  return (
    <span
      title={title}
      className={cn(
        "inline-flex items-center whitespace-nowrap rounded-md px-1.5 py-0.5 text-[11px] font-medium leading-4 ring-1 ring-inset",
        tones[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

const severityTones: Record<string, BadgeTone> = {
  critical: "solidRed",
  major: "orange",
  minor: "amber",
  info: "blue",
};

/** Hex colours matching severity badges, for PdfViewer highlight overlays. */
export const SEVERITY_COLORS: Record<string, string> = {
  critical: "#e11d48",
  major: "#ea580c",
  minor: "#d97706",
  info: "#0891b2",
};

export function SeverityBadge({ severity, className }: { severity: string; className?: string }) {
  return (
    <Badge tone={severityTones[severity] ?? "neutral"} className={cn("font-mono uppercase tracking-wider", className)}>
      {severity}
    </Badge>
  );
}

const statusTones: Record<string, BadgeTone> = {
  queued: "neutral",
  processing: "blue",
  verified: "green",
  suspicious: "red",
  failed: "red",
  done: "green",
  ok: "green",
};

export function StatusBadge({ status, className, label }: { status: string; className?: string; label?: string }) {
  return (
    <Badge tone={statusTones[status] ?? "neutral"} className={className}>
      {label ?? humanize(status)}
    </Badge>
  );
}
