"use client";
import { Suspense, useEffect, useState, type FormEvent } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { motion } from "motion/react";
import { ArrowUpRight, ShieldCheck } from "lucide-react";
import { errorMessage } from "@tradeeagle/api-client";
import { Button, ErrorBanner, Field, Input } from "@tradeeagle/ui";
import { useAuth } from "@/lib/auth-context";
import { AUTH_MODE } from "@/lib/auth";
import { DEFAULT_TENANT } from "@/lib/config";
import { STAGES } from "@/lib/stages";
import { LogoMark, Wordmark } from "@/components/fx/Logo";
import { ThemeToggle } from "@/components/fx/ThemeToggle";

function LoginForm() {
  const { login, status } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next");
  const target = next && next.startsWith("/") && !next.startsWith("//") ? next : "/dashboard";

  const [email, setEmail] = useState("examiner@demo-bank.test");
  const [tenant, setTenant] = useState(DEFAULT_TENANT);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (status === "authenticated") router.replace(target);
  }, [status, router, target]);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await login(email.trim(), ["examiner"], tenant.trim());
      router.replace(target);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="relative flex min-h-screen lg:grid-cols-[1.5fr_1fr]">
      <ThemeToggle className="absolute right-5 top-5 z-10" />
      {/* ---- hero */}
      <section className="relative hidden flex-col justify-between overflow-hidden px-12 py-12 lg:flex">
        <div className="flex items-center gap-3">
          <LogoMark size={36} />
          <Wordmark className="text-lg" />
        </div>
        <div className="relative z-[1] max-w-xl">
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, ease: [0.2, 0.8, 0.2, 1] }}
          >
            <div className="eyebrow mb-4">Trade document verification</div>
            <h1 className="font-display text-5xl font-semibold leading-[1.05] tracking-tight text-ink">
              Every document checked.
              <br />
              <span className="text-gradient">Every value on the page.</span>
            </h1>
            <p className="mt-5 max-w-md text-[15px] leading-7 text-muted">
              Upload a deal&apos;s documents and watch each one get read, classified, extracted and checked against a
              50-rule rulebook — with evidence you can click.
            </p>
          </motion.div>
          <ol className="mt-10 grid max-w-lg grid-cols-3 gap-2">
            {STAGES.map((s, i) => {
              const Icon = s.icon;
              return (
                <motion.li
                  key={s.key}
                  initial={{ opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.25 + i * 0.08, type: "spring", stiffness: 200, damping: 22 }}
                  className="glass flex items-center gap-2.5 rounded-xl px-3 py-2.5"
                >
                  <Icon size={15} className="text-accent" strokeWidth={1.8} />
                  <span className="text-xs font-medium text-ink">{s.label}</span>
                </motion.li>
              );
            })}
          </ol>
        </div>
        <Orbit />
        <div className="relative z-[1] font-mono text-[11px] text-faint">UCP 600 · ISBP 821 · evidence-grounded AI · tamper-evident audit</div>
      </section>

      {/* ---- sign-in */}
      <section className="flex items-center justify-center px-5 py-12">
        <motion.div
          initial={{ opacity: 0, y: 20, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ duration: 0.5, ease: [0.2, 0.8, 0.2, 1] }}
          className="w-full max-w-sm"
        >
          <div className="mb-8 flex items-center gap-3 lg:hidden">
            <LogoMark size={32} />
            <Wordmark className="text-lg" />
          </div>
          <div className="glass-strong edge-glow p-7">
            <div className="mb-6 flex items-center gap-3">
              <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-accent/40 bg-accent/10 text-accent shadow-glow">
                <ShieldCheck size={18} />
              </span>
              <div>
                <h2 className="font-display text-lg font-semibold text-ink">Examiner sign-in</h2>
                <p className="text-xs text-muted">Document verification workspace</p>
              </div>
            </div>
            {AUTH_MODE !== "dev" ? (
              <p className="text-sm text-muted">
                Single sign-on (Keycloak) is not configured in this build. Set <code className="text-accent">NEXT_PUBLIC_AUTH_MODE=dev</code>{" "}
                to use the development login.
              </p>
            ) : (
              <form onSubmit={onSubmit} className="space-y-4">
                <Field label="Work e-mail" required>
                  <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
                </Field>
                <Field label="Bank tenant">
                  <Input value={tenant} onChange={(e) => setTenant(e.target.value)} />
                </Field>
                <div className="flex items-center justify-between rounded-xl border border-line/10 bg-haze/[0.03] px-3 py-2.5 text-xs">
                  <span className="text-muted">Role</span>
                  <span className="rounded-full bg-accent/15 px-2 py-0.5 font-mono text-[10px] font-medium uppercase tracking-wider text-accent">
                    Examiner
                  </span>
                </div>
                {error && <ErrorBanner error={error} />}
                <Button type="submit" variant="primary" className="w-full" loading={submitting}>
                  Enter workspace <ArrowUpRight size={15} />
                </Button>
                <p className="text-center text-[11px] text-faint">
                  Development login (<code>AUTH_MODE=dev</code>). Production uses Keycloak SSO.
                </p>
              </form>
            )}
          </div>
        </motion.div>
      </section>
    </div>
  );
}

/** Decorative orbit: the pipeline steps circling a verified core. */
function Orbit() {
  return (
    <div aria-hidden="true" className="pointer-events-none absolute -right-64 top-1/2 hidden h-[560px] w-[560px] -translate-y-1/2 opacity-70 2xl:block">
      <div className="absolute inset-0 rounded-full border border-line/10" />
      <div className="absolute inset-[70px] rounded-full border border-dashed border-accent/20" />
      <div className="absolute inset-[150px] rounded-full border border-line/10" />
      <div className="absolute inset-[230px] rounded-full bg-accent/20 blur-2xl" />
      <div className="absolute inset-[248px] flex items-center justify-center rounded-full border border-accent/40 bg-panel/80 shadow-glow">
        <LogoMark size={34} />
      </div>
      <div className="absolute inset-0 animate-orbit-slow">
        {STAGES.map((s, i) => {
          const a = (i / STAGES.length) * Math.PI * 2;
          const r = 280;
          const Icon = s.icon;
          return (
            <span
              key={s.key}
              className="absolute flex h-11 w-11 items-center justify-center rounded-2xl border border-line/15 bg-panel/80 text-accent shadow-lift backdrop-blur"
              // Fixed-precision strings: the server and the browser stringify float results differently, which
              // breaks hydration if raw Math.cos/sin numbers are passed through.
              style={{ left: `${(280 + Math.cos(a) * r - 22).toFixed(2)}px`, top: `${(280 + Math.sin(a) * r - 22).toFixed(2)}px` }}
            >
              <Icon size={17} strokeWidth={1.8} />
            </span>
          );
        })}
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginForm />
    </Suspense>
  );
}
