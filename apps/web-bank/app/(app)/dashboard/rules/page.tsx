"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { ArrowLeft, Search } from "lucide-react";
import type { RuleSeverity, RulebookEntry } from "@tradeeagle/api-client";
import { Button, EmptyState, ErrorBanner, Input, SeverityBadge, Spinner, cn, humanize, useAsync } from "@tradeeagle/ui";
import { useAuth } from "@/lib/auth-context";
import { PageHeader } from "@/components/AppShell";
import { AnimatedNumber } from "@/components/fx/AnimatedNumber";
import { vdocTypeLabel } from "@/components/verification/shared";

const SEVERITY_ORDER: Record<RuleSeverity, number> = { critical: 0, major: 1, minor: 2, info: 3 };
const SEVERITIES: { key: RuleSeverity; label: string; v: string }[] = [
  { key: "critical", label: "Critical", v: "--bad" },
  { key: "major", label: "Major", v: "--warn" },
  { key: "minor", label: "Minor", v: "--accent" },
  { key: "info", label: "Info", v: "--faint" },
];

export default function RulebookPage() {
  const { api } = useAuth();
  const rules = useAsync(() => api.listVerificationRules(), []);
  const [search, setSearch] = useState("");
  const [severity, setSeverity] = useState<RuleSeverity | "">("");

  const bySeverity = useMemo(() => {
    const m: Record<RuleSeverity, number> = { critical: 0, major: 0, minor: 0, info: 0 };
    for (const r of rules.data ?? []) m[r.severity] += 1;
    return m;
  }, [rules.data]);

  const groups = useMemo(() => {
    const needle = search.trim().toLowerCase();
    const filtered = (rules.data ?? []).filter((r) => {
      if (severity && r.severity !== severity) return false;
      if (!needle) return true;
      const hay = [r.id, r.title, r.category, r.description, ...r.refs, ...r.applies_to.map(vdocTypeLabel)].join(" ").toLowerCase();
      return hay.includes(needle);
    });
    const m = new Map<string, RulebookEntry[]>();
    for (const r of filtered) {
      const list = m.get(r.category) ?? [];
      list.push(r);
      m.set(r.category, list);
    }
    return [...m.entries()]
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([category, list]) => ({
        category,
        list: list.sort((a, b) => SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity] || a.id.localeCompare(b.id)),
      }));
  }, [rules.data, search, severity]);

  const total = rules.data?.length ?? 0;
  const shown = groups.reduce((n, g) => n + g.list.length, 0);

  return (
    <div className="mx-auto max-w-[1600px] px-4 pb-12 pt-2 md:px-6">
      <PageHeader
        eyebrow="Validation logic"
        title="Rulebook"
        subtitle={`${total} rule${total === 1 ? "" : "s"} run on every uploaded document — on its own and across the documents of its pack.`}
        actions={
          <Link href="/dashboard">
            <Button size="sm" variant="ghost">
              <ArrowLeft size={14} /> Command center
            </Button>
          </Link>
        }
      />

      {/* ---- severity chips */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {SEVERITIES.map((s, i) => {
          const active = severity === s.key;
          return (
            <motion.button
              key={s.key}
              type="button"
              onClick={() => setSeverity(active ? "" : s.key)}
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.05, type: "spring", stiffness: 240, damping: 24 }}
              whileHover={{ y: -2 }}
              className={cn("glass relative overflow-hidden px-4 py-3 text-left", active && "shadow-lift")}
              style={active ? { borderColor: `rgb(var(${s.v}) / 0.5)` } : undefined}
              aria-pressed={active}
            >
              <span
                aria-hidden="true"
                className="pointer-events-none absolute -right-6 -top-6 h-20 w-20 rounded-full opacity-40 blur-2xl"
                style={{ background: `rgb(var(${s.v}) / 0.6)` }}
              />
              <div className="relative text-[11px] font-medium uppercase tracking-[0.14em]" style={{ color: `rgb(var(${s.v}))` }}>
                {s.label}
              </div>
              <div className="relative mt-1 font-display text-2xl font-semibold text-ink">
                <AnimatedNumber value={bySeverity[s.key]} />
              </div>
            </motion.button>
          );
        })}
      </div>

      {/* ---- search */}
      <div className="glass mt-4 flex flex-wrap items-center gap-3 px-4 py-3">
        <div className="relative w-[28rem] max-w-full">
          <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-faint" />
          <Input
            placeholder="Search rule id, title, document type, UCP/ISBP reference…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="h-9 pl-9 text-sm"
            aria-label="Search rules"
          />
        </div>
        {severity && (
          <button type="button" onClick={() => setSeverity("")} className="text-xs text-accent hover:underline">
            Clear severity filter
          </button>
        )}
        <span className="ml-auto font-mono text-xs text-muted">{rules.loading ? <Spinner size={12} /> : `${shown} / ${total}`}</span>
      </div>

      {!!rules.error && <ErrorBanner error={rules.error} onRetry={() => void rules.reload()} className="mt-4" />}

      {/* ---- categories */}
      <div className="mt-6 space-y-8">
        <AnimatePresence initial={false}>
          {groups.map((g) => (
            <motion.section key={g.category} layout initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
              <div className="mb-3 flex items-center gap-3">
                <h2 className="font-display text-sm font-semibold text-ink">{humanize(g.category)}</h2>
                <span className="font-mono text-[11px] text-faint">{g.list.length}</span>
                <span className="h-px flex-1 bg-gradient-to-r from-line/15 to-transparent" />
              </div>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2 2xl:grid-cols-3">
                {g.list.map((r, i) => (
                  <motion.article
                    key={r.id}
                    layout
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: Math.min(i, 10) * 0.02 }}
                    className="glass group flex flex-col p-4 transition-colors hover:border-accent/30"
                  >
                    <div className="flex items-center gap-2">
                      <span className="rounded-md border border-line/15 bg-haze/[0.04] px-1.5 py-0.5 font-mono text-[10px] text-accent">{r.id}</span>
                      <SeverityBadge severity={r.severity} />
                    </div>
                    <h3 className="mt-2 text-sm font-medium text-ink">{r.title}</h3>
                    {r.description && <p className="mt-1 text-xs leading-5 text-muted">{r.description}</p>}
                    <div className="mt-auto pt-3">
                      <div className="text-[11px] text-faint">
                        <span className="text-muted">Applies to </span>
                        {r.applies_to.map((t) => vdocTypeLabel(t)).join(", ") || "all documents"}
                      </div>
                      {r.refs.length > 0 && (
                        <div className="mt-2 flex flex-wrap gap-1">
                          {r.refs.map((ref) => (
                            <span key={ref} className="rounded-full border border-line/15 px-2 py-px text-[10px] text-muted">
                              {ref}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  </motion.article>
                ))}
              </div>
            </motion.section>
          ))}
        </AnimatePresence>
      </div>
      {!rules.loading && !rules.error && groups.length === 0 && (
        <EmptyState title={total ? "No rules match the search" : "The rulebook is empty"} className="mt-6" />
      )}
    </div>
  );
}
