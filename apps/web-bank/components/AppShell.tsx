"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { motion } from "motion/react";
import { BookOpen, BrainCircuit, Cpu, LayoutGrid, LogOut } from "lucide-react";
import type { HealthResponse } from "@tradeeagle/api-client";
import { Button, ErrorBanner, PageSpinner, cn } from "@tradeeagle/ui";
import { useAuth } from "@/lib/auth-context";
import { LogoMark, Wordmark } from "@/components/fx/Logo";
import { ThemeToggle } from "@/components/fx/ThemeToggle";

const NAV = [
  { href: "/dashboard", label: "Verification", icon: LayoutGrid, match: (p: string) => p === "/dashboard" || p.startsWith("/dashboard/documents") },
  { href: "/dashboard/rules", label: "Rulebook", icon: BookOpen, match: (p: string) => p.startsWith("/dashboard/rules") },
  { href: "/dashboard/ai-usage", label: "AI usage", icon: BrainCircuit, match: (p: string) => p.startsWith("/dashboard/ai-usage") },
];

export function AppShell({ children }: { children: ReactNode }) {
  const { status, me, logout, error, refreshMe } = useAuth();
  const pathname = usePathname() || "/";
  const router = useRouter();

  useEffect(() => {
    if (status === "anonymous") router.replace(`/login?next=${encodeURIComponent(pathname)}`);
  }, [status, router, pathname]);

  if (status === "loading" || status === "anonymous") return <PageSpinner label="Signing in…" />;
  if (status === "error")
    return (
      <div className="mx-auto mt-24 max-w-lg space-y-3 px-4">
        <ErrorBanner error={error} onRetry={() => void refreshMe()} />
        <Button size="sm" onClick={logout}>
          Back to login
        </Button>
      </div>
    );

  const initials = (me?.display_name || me?.email || "?").slice(0, 2).toUpperCase();

  return (
    <div className="flex h-screen">
      {/* ---- floating dock */}
      <aside className="relative z-20 hidden shrink-0 p-3 md:block">
        <nav className="glass-strong flex h-full w-[68px] flex-col items-center gap-2 py-4">
          <Link href="/dashboard" className="mb-4" aria-label="TradeEagle home">
            <LogoMark size={34} />
          </Link>
          {NAV.map((n) => {
            const active = n.match(pathname);
            const Icon = n.icon;
            return (
              <Link
                key={n.href}
                href={n.href}
                aria-label={n.label}
                className="group relative flex h-11 w-11 items-center justify-center rounded-xl"
              >
                {active && (
                  <motion.span
                    layoutId="dock-active"
                    className="absolute inset-0 rounded-xl border border-accent/40 bg-accent/15 shadow-glow"
                    transition={{ type: "spring", stiffness: 380, damping: 30 }}
                  />
                )}
                <Icon size={19} strokeWidth={1.8} className={cn("relative transition-colors", active ? "text-accent" : "text-muted group-hover:text-ink")} />
                <span className="pointer-events-none absolute left-full ml-3 whitespace-nowrap rounded-lg border border-line/15 bg-panel/95 px-2.5 py-1 text-xs text-ink opacity-0 shadow-lift backdrop-blur transition-all duration-150 group-hover:translate-x-0.5 group-hover:opacity-100">
                  {n.label}
                </span>
              </Link>
            );
          })}
          <div className="mt-auto flex flex-col items-center gap-3">
            <span
              className="flex h-9 w-9 items-center justify-center rounded-full border border-line/20 bg-accent/15 font-display text-xs font-semibold text-ink"
              title={`${me?.email ?? ""} · Examiner`}
            >
              {initials}
            </span>
            <button
              type="button"
              onClick={logout}
              aria-label="Sign out"
              title="Sign out"
              className="flex h-9 w-9 items-center justify-center rounded-xl text-faint transition-colors hover:bg-haze/[0.06] hover:text-bad"
            >
              <LogOut size={16} />
            </button>
          </div>
        </nav>
      </aside>

      {/* ---- main column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar onLogout={logout} email={me?.email} tenant={me?.tenant.name} />
        <main className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden">
          {/* enter-only transition: the app router swaps children at once, so an exit animation would show the new page */}
          <motion.div
            key={pathname}
            initial={{ opacity: 0, y: 10, filter: "blur(4px)" }}
            animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
            transition={{ duration: 0.32, ease: [0.2, 0.8, 0.2, 1] }}
            className="min-h-full"
          >
            {children}
          </motion.div>
        </main>
      </div>
    </div>
  );
}

function TopBar({ onLogout, email, tenant }: { onLogout: () => void; email?: string; tenant?: string }) {
  const { api } = useAuth();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [down, setDown] = useState(false);
  useEffect(() => {
    let alive = true;
    const ping = () =>
      api
        .health()
        .then((h) => alive && (setHealth(h), setDown(false)))
        .catch(() => alive && setDown(true));
    void ping();
    const h = setInterval(ping, 30000);
    return () => {
      alive = false;
      clearInterval(h);
    };
  }, [api]);
  const provider = typeof health?.llm_provider === "string" ? health.llm_provider : null;

  return (
    <header className="flex h-16 shrink-0 items-center gap-4 px-4 md:px-6">
      <Link href="/dashboard" className="flex items-center gap-2 md:hidden">
        <LogoMark size={26} />
        <Wordmark className="text-sm" />
      </Link>
      <div className="hidden md:block">
        <Wordmark className="text-[15px]" />
        <div className="eyebrow mt-0.5">Document verification &amp; validation</div>
      </div>
      <div className="ml-auto flex items-center gap-2">
        <span
          className={cn(
            "hidden items-center gap-2 rounded-full border px-3 py-1.5 text-[11px] font-medium sm:flex",
            down ? "border-bad/40 bg-bad/10 text-bad" : "border-line/15 bg-haze/[0.03] text-muted",
          )}
          title={down ? "The API is not reachable" : "API online"}
        >
          <span className="relative flex h-1.5 w-1.5">
            {!down && <span className="absolute inset-0 rounded-full bg-ok animate-pulse-ring" />}
            <span className={cn("relative h-1.5 w-1.5 rounded-full", down ? "bg-bad" : "bg-ok")} />
          </span>
          {down ? "API offline" : "Systems nominal"}
          {provider && !down && (
            <span className="flex items-center gap-1 border-l border-line/15 pl-2 font-mono text-[10px] uppercase text-faint">
              <Cpu size={11} /> {provider}
            </span>
          )}
        </span>
        <span className="hidden items-center gap-2 rounded-full border border-line/15 bg-haze/[0.03] py-1 pl-1 pr-3 text-xs lg:flex">
          <span className="rounded-full bg-accent/15 px-2 py-0.5 font-mono text-[10px] font-medium uppercase tracking-wider text-accent">
            Examiner
          </span>
          <span className="max-w-[180px] truncate text-muted">{email}</span>
          {tenant && <span className="text-faint">· {tenant}</span>}
        </span>
        <ThemeToggle />
        <button
          type="button"
          onClick={onLogout}
          className="rounded-lg p-2 text-faint transition-colors hover:bg-haze/[0.06] hover:text-ink md:hidden"
          aria-label="Sign out"
        >
          <LogOut size={16} />
        </button>
      </div>
    </header>
  );
}

/** Page title row used by every screen. */
export function PageHeader({
  eyebrow,
  title,
  subtitle,
  actions,
}: {
  eyebrow?: ReactNode;
  title: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {eyebrow && <div className="eyebrow mb-1.5">{eyebrow}</div>}
        <h1 className="font-display text-2xl font-semibold tracking-tight text-ink sm:text-[28px]">{title}</h1>
        {subtitle && <div className="mt-1.5 max-w-2xl text-sm text-muted">{subtitle}</div>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
