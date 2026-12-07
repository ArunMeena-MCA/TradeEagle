import { useId } from "react";
import { cn } from "@tradeeagle/ui";

/** TradeEagle mark: a stylised wing over a check — verification in flight. */
export function LogoMark({ size = 28, className }: { size?: number; className?: string }) {
  // unique per instance: a shared id breaks when the first instance is inside a display:none parent
  const id = `te-mark-${useId().replace(/:/g, "")}`;
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" className={cn("shrink-0", className)} aria-hidden="true">
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse">
          <stop stopColor="rgb(56 214 255)" />
          <stop offset="1" stopColor="rgb(139 108 255)" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="30" height="30" rx="9" fill={`url(#${id})`} opacity="0.14" />
      <rect x="1.5" y="1.5" width="29" height="29" rx="8.5" stroke={`url(#${id})`} strokeOpacity="0.55" />
      <path d="M6 13.5c4.5-1.2 8.2-.2 10 3.2 1.9-4.6 5.4-7.5 10-8.2-2.8 2.4-4.6 5.5-5.4 9.6" stroke={`url(#${id})`} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M10.5 19.5l3.6 3.5 7.4-7.6" stroke={`url(#${id})`} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Wordmark({ className }: { className?: string }) {
  return (
    <span className={cn("font-display font-semibold tracking-tight text-ink", className)}>
      Trade<span className="text-gradient">Eagle</span>
    </span>
  );
}
