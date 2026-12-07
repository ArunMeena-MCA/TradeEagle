import type { Config } from "tailwindcss";

/** Colours are CSS variables (space-separated RGB) defined in app/globals.css, so opacity modifiers work. */
const token = (name: string) => `rgb(var(--${name}) / <alpha-value>)`;

const config: Config = {
  // relative: resolve globs from this file, not from the shell's working directory (works from the repo root too)
  content: {
    relative: true,
    files: [
      "./app/**/*.{ts,tsx}",
      "./components/**/*.{ts,tsx}",
      "./lib/**/*.{ts,tsx}",
      "../../packages/ts-ui/src/**/*.{ts,tsx}",
    ],
  },
  theme: {
    extend: {
      colors: {
        void: token("void"),
        panel: token("panel"),
        raised: token("raised"),
        ink: token("ink"),
        muted: token("muted"),
        faint: token("faint"),
        line: token("line"),
        accent: token("accent"),
        accent2: token("accent-2"),
        ok: token("ok"),
        bad: token("bad"),
        warn: token("warn"),
        manual: token("manual"),
        haze: token("haze"),
        "chart-1": token("chart-1"),
        "chart-2": token("chart-2"),
      },
      fontFamily: {
        sans: ["var(--font-sans)", "ui-sans-serif", "system-ui", "sans-serif"],
        display: ["var(--font-display)", "var(--font-sans)", "ui-sans-serif", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "SFMono-Regular", "Consolas", "monospace"],
      },
      boxShadow: {
        glass: "var(--shadow-glass)",
        lift: "var(--shadow-lift)",
        glow: "0 0 0 1px rgb(var(--accent) / 0.35), 0 0 24px -4px rgb(var(--accent) / 0.55)",
        "glow-ok": "0 0 0 1px rgb(var(--ok) / 0.35), 0 0 22px -6px rgb(var(--ok) / 0.6)",
        "glow-bad": "0 0 0 1px rgb(var(--bad) / 0.35), 0 0 22px -6px rgb(var(--bad) / 0.6)",
      },
      backgroundImage: {
        "accent-gradient": "linear-gradient(135deg, rgb(var(--accent)) 0%, rgb(var(--accent-2)) 100%)",
        "panel-sheen": "linear-gradient(180deg, rgb(var(--haze) / 0.045) 0%, rgb(var(--haze) / 0.01) 100%)",
      },
      keyframes: {
        "pulse-ring": {
          "0%": { transform: "scale(0.9)", opacity: "0.7" },
          "100%": { transform: "scale(1.9)", opacity: "0" },
        },
        shimmer: { "0%": { backgroundPosition: "-200% 0" }, "100%": { backgroundPosition: "200% 0" } },
        "dash-flow": { to: { strokeDashoffset: "-24" } },
        "orbit": { to: { transform: "rotate(360deg)" } },
        "float-y": { "0%, 100%": { transform: "translateY(0)" }, "50%": { transform: "translateY(-6px)" } },
      },
      animation: {
        "pulse-ring": "pulse-ring 1.6s cubic-bezier(0.2, 0.7, 0.3, 1) infinite",
        shimmer: "shimmer 2.2s linear infinite",
        "dash-flow": "dash-flow 0.9s linear infinite",
        orbit: "orbit 18s linear infinite",
        "orbit-slow": "orbit 36s linear infinite",
        "float-y": "float-y 6s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};

export default config;
