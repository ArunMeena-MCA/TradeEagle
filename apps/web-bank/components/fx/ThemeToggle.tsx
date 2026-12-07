"use client";
import { AnimatePresence, motion } from "motion/react";
import { Moon, Sun } from "lucide-react";
import { cn } from "@tradeeagle/ui";
import { useTheme } from "@/lib/theme";

/** Light / dark switch: a sliding knob carrying the current icon. */
export function ThemeToggle({ className }: { className?: string }) {
  const [theme, setTheme] = useTheme();
  const light = theme === "light";
  return (
    <button
      type="button"
      role="switch"
      aria-checked={light}
      aria-label={light ? "Switch to dark mode" : "Switch to light mode"}
      title={light ? "Dark mode" : "Light mode"}
      onClick={() => setTheme(light ? "dark" : "light")}
      className={cn(
        "relative flex h-8 w-[60px] shrink-0 items-center rounded-full border border-line/15 bg-haze/[0.04] px-1 transition-colors hover:border-accent/40",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/50",
        className,
      )}
    >
      {/* faint track icons */}
      <Moon size={12} className="absolute left-2 text-faint" aria-hidden="true" />
      <Sun size={12} className="absolute right-2 text-faint" aria-hidden="true" />
      <motion.span
        layout
        transition={{ type: "spring", stiffness: 500, damping: 32 }}
        className={cn(
          "relative z-[1] flex h-6 w-6 items-center justify-center rounded-full bg-accent-gradient text-void shadow-glow",
          light ? "ml-auto" : "ml-0",
        )}
      >
        <AnimatePresence mode="wait" initial={false}>
          <motion.span
            key={theme}
            initial={{ rotate: -90, scale: 0.4, opacity: 0 }}
            animate={{ rotate: 0, scale: 1, opacity: 1 }}
            exit={{ rotate: 90, scale: 0.4, opacity: 0 }}
            transition={{ duration: 0.18 }}
            className="flex"
          >
            {light ? <Sun size={13} strokeWidth={2.2} /> : <Moon size={13} strokeWidth={2.2} />}
          </motion.span>
        </AnimatePresence>
      </motion.span>
    </button>
  );
}
