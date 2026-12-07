"use client";
import type { ReactNode } from "react";
import { cn } from "./cn";

export interface TabItem<K extends string> {
  key: K;
  label: ReactNode;
  count?: number;
}

/** Segmented tab bar. */
export function Tabs<K extends string>({
  items,
  active,
  onChange,
  className,
}: {
  items: TabItem<K>[];
  active: K;
  onChange: (key: K) => void;
  className?: string;
}) {
  return (
    <div className={cn("flex gap-1 border-b border-line/10 p-2", className)} role="tablist">
      {items.map((t) => {
        const on = t.key === active;
        return (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={on}
            onClick={() => onChange(t.key)}
            className={cn(
              "relative flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all duration-200",
              on
                ? "bg-haze/[0.08] text-ink shadow-[inset_0_1px_0_rgb(255_255_255/0.08)] ring-1 ring-inset ring-line/15"
                : "text-muted hover:bg-haze/[0.04] hover:text-ink",
            )}
          >
            {t.label}
            {t.count !== undefined && (
              <span
                className={cn(
                  "rounded-full px-1.5 font-mono text-[10px] leading-4",
                  on ? "bg-accent/20 text-accent" : "bg-haze/[0.06] text-muted",
                )}
              >
                {t.count}
              </span>
            )}
            {on && <span className="absolute inset-x-3 -bottom-[9px] h-px bg-accent/80 shadow-[0_0_8px_rgb(var(--accent))]" />}
          </button>
        );
      })}
    </div>
  );
}
