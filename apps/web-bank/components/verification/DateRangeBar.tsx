"use client";
import { useEffect, useRef, useState } from "react";
import { CalendarDays } from "lucide-react";
import { Select, cn } from "@tradeeagle/ui";

/** A calendar day in the browser's local time, as `YYYY-MM-DD`. */
export type Day = string;

export type RangePreset = "today" | "yesterday" | "last_week" | "last_month" | "custom";

export interface DateRange {
  preset: RangePreset;
  from: Day;
  to: Day;
}

const PRESETS: { key: RangePreset; label: string }[] = [
  { key: "today", label: "Today" },
  { key: "yesterday", label: "Yesterday" },
  { key: "last_week", label: "Last week" },
  { key: "last_month", label: "Last month" },
  { key: "custom", label: "Custom range" },
];

const pad = (n: number) => String(n).padStart(2, "0");
const toDay = (d: Date): Day => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const parseDay = (s: Day) => {
  const [y, m, d] = s.split("-").map(Number);
  return new Date(y, m - 1, d);
};
const addDays = (s: Day, n: number) => {
  const d = parseDay(s);
  d.setDate(d.getDate() + n);
  return toDay(d);
};

/** `YYYY-MM-DD` → `DD/MM/YYYY`. */
export const fmtDay = (s: Day) => {
  const [y, m, d] = s.split("-");
  return `${d}/${m}/${y}`;
};

/** `DD/MM/YYYY` (also `DD-MM-YYYY`, `DD.MM.YYYY` or `DDMMYYYY`) → `YYYY-MM-DD`, or null if not a real date. */
function parseDdmmyyyy(text: string): Day | null {
  const m = text.trim().match(/^(\d{1,2})[/.\-]?(\d{1,2})[/.\-]?(\d{4})$/);
  if (!m) return null;
  const [d, mo, y] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const date = new Date(y, mo - 1, d);
  if (date.getFullYear() !== y || date.getMonth() !== mo - 1 || date.getDate() !== d) return null;
  return toDay(date);
}

/** Inclusive day range for a preset; "last week"/"last month" end today. */
export function presetRange(preset: Exclude<RangePreset, "custom">, now = new Date()): DateRange {
  const today = toDay(now);
  switch (preset) {
    case "today":
      return { preset, from: today, to: today };
    case "yesterday": {
      const y = addDays(today, -1);
      return { preset, from: y, to: y };
    }
    case "last_week":
      return { preset, from: addDays(today, -6), to: today };
    case "last_month": {
      const d = new Date(now.getFullYear(), now.getMonth() - 1, now.getDate() + 1);
      return { preset, from: toDay(d), to: today };
    }
  }
}

/** Upload-time window for the API: start of `from` (inclusive) to start of the day after `to` (exclusive). */
export function rangeToInstants(r: DateRange) {
  return { uploaded_from: parseDay(r.from).toISOString(), uploaded_to: parseDay(addDays(r.to, 1)).toISOString() };
}

export function rangeLabel(r: DateRange) {
  if (r.preset !== "custom") return PRESETS.find((p) => p.key === r.preset)!.label;
  return r.from === r.to ? fmtDay(r.from) : `${fmtDay(r.from)} – ${fmtDay(r.to)}`;
}

export function DateRangeBar({ value, onChange }: { value: DateRange; onChange: (r: DateRange) => void }) {
  const setFrom = (from: Day) => onChange({ preset: "custom", from, to: from > value.to ? from : value.to });
  const setTo = (to: Day) => onChange({ preset: "custom", from: to < value.from ? to : value.from, to });
  return (
    <div className="glass flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-2.5">
      <span className="eyebrow mr-1">Period</span>
      <div className="w-40">
        <Select
          value={value.preset}
          onChange={(e) => {
            const p = e.target.value as RangePreset;
            if (p !== "custom") onChange(presetRange(p));
            else onChange({ ...value, preset: "custom" });
          }}
          className="h-8 text-xs"
          aria-label="Date range preset"
        >
          {PRESETS.map((p) => (
            <option key={p.key} value={p.key}>
              {p.label}
            </option>
          ))}
        </Select>
      </div>
      <div className="flex items-center gap-2 text-xs text-muted">
        <DayField value={value.from} max={value.to} onChange={setFrom} label="From date" />
        <span>to</span>
        <DayField value={value.to} min={value.from} onChange={setTo} label="To date" />
      </div>
    </div>
  );
}

/** A DD/MM/YYYY text field with a native calendar picker behind the icon. */
function DayField({
  value,
  min,
  max,
  onChange,
  label,
}: {
  value: Day;
  min?: Day;
  max?: Day;
  onChange: (d: Day) => void;
  label: string;
}) {
  const [text, setText] = useState(fmtDay(value));
  const [invalid, setInvalid] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  useEffect(() => {
    setText(fmtDay(value));
    setInvalid(false);
  }, [value]);

  const commit = () => {
    const d = parseDdmmyyyy(text);
    if (!d) {
      setInvalid(true);
      return;
    }
    setInvalid(false);
    if (d !== value) onChange(d);
    else setText(fmtDay(value));
  };

  return (
    <div
      className={cn(
        "relative flex h-8 items-center rounded-xl border bg-haze/[0.03] pl-2.5 pr-1",
        invalid ? "border-bad/50" : "border-line/10 focus-within:border-accent/40",
      )}
    >
      <input
        value={text}
        onChange={(e) => setText(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => e.key === "Enter" && commit()}
        placeholder="DD/MM/YYYY"
        inputMode="numeric"
        aria-label={label}
        aria-invalid={invalid}
        title={invalid ? "Enter a valid date as DD/MM/YYYY" : undefined}
        className="w-[84px] bg-transparent font-mono text-xs text-ink outline-none placeholder:text-faint"
      />
      <button
        type="button"
        onClick={() => {
          const el = picker.current;
          if (!el) return;
          try {
            el.showPicker();
          } catch {
            el.focus();
          }
        }}
        className="flex h-6 w-6 items-center justify-center rounded-lg text-faint transition-colors hover:text-ink"
        aria-label={`Pick ${label.toLowerCase()}`}
      >
        <CalendarDays size={13} />
      </button>
      <input
        ref={picker}
        type="date"
        tabIndex={-1}
        aria-hidden="true"
        value={value}
        min={min}
        max={max}
        onChange={(e) => e.target.value && onChange(e.target.value)}
        className="pointer-events-none absolute bottom-0 right-0 h-0 w-0 opacity-0"
      />
    </div>
  );
}
