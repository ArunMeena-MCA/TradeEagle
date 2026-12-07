"use client";
import { motion } from "motion/react";
import { cn } from "@tradeeagle/ui";

/** Circular gauge for the share of applicable checks passed (0-1). */
export function ScoreRing({
  score,
  size = 44,
  stroke = 4,
  className,
  label = true,
}: {
  score: number | null | undefined;
  size?: number;
  stroke?: number;
  className?: string;
  label?: boolean;
}) {
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const has = score !== null && score !== undefined;
  const pct = has ? Math.max(0, Math.min(1, score)) : 0;
  const color = !has ? "rgb(var(--faint))" : pct >= 0.9 ? "rgb(var(--ok))" : pct >= 0.7 ? "rgb(var(--warn))" : "rgb(var(--bad))";
  return (
    <span
      className={cn("relative inline-flex shrink-0 items-center justify-center", className)}
      style={{ width: size, height: size }}
      title={has ? `${Math.round(pct * 100)}% of applicable checks passed` : "Not scored yet"}
    >
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="rgb(var(--line) / 0.12)" strokeWidth={stroke} />
        <motion.circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke={color}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={c}
          initial={{ strokeDashoffset: c }}
          animate={{ strokeDashoffset: c * (1 - pct) }}
          transition={{ type: "spring", stiffness: 60, damping: 18 }}
          style={{ filter: has ? `drop-shadow(0 0 4px ${color})` : undefined }}
        />
      </svg>
      {label && (
        <span className="absolute font-mono text-[10px] font-semibold tabular-nums text-ink" style={{ fontSize: Math.max(9, size / 4.4) }}>
          {has ? Math.round(pct * 100) : "–"}
        </span>
      )}
    </span>
  );
}
