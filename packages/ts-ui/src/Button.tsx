import { forwardRef, type ButtonHTMLAttributes } from "react";
import { cn } from "./cn";
import { Spinner } from "./Spinner";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger" | "success" | "warning";
export type ButtonSize = "xs" | "sm" | "md";

const variants: Record<ButtonVariant, string> = {
  primary:
    "bg-accent-gradient text-void font-semibold shadow-[0_8px_24px_-10px_rgb(var(--accent)/0.8)] hover:brightness-110 border border-white/10",
  secondary: "bg-haze/[0.04] text-ink border border-line/15 hover:bg-haze/[0.08] hover:border-line/25",
  ghost: "bg-transparent text-muted border border-transparent hover:bg-haze/[0.06] hover:text-ink",
  danger: "bg-bad/15 text-bad border border-bad/35 hover:bg-bad/25 hover:shadow-glow-bad",
  success: "bg-ok/15 text-ok border border-ok/35 hover:bg-ok/25 hover:shadow-glow-ok",
  warning: "bg-warn/15 text-warn border border-warn/35 hover:bg-warn/25",
};

const sizes: Record<ButtonSize, string> = {
  xs: "h-7 px-2.5 text-xs gap-1 rounded-lg",
  sm: "h-8 px-3 text-xs gap-1.5 rounded-lg",
  md: "h-10 px-4 text-sm gap-2 rounded-xl",
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "secondary", size = "md", loading = false, className, children, disabled, type = "button", ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      disabled={disabled || loading}
      className={cn(
        "inline-flex select-none items-center justify-center whitespace-nowrap font-medium transition-all duration-200",
        "focus:outline-none focus-visible:ring-2 focus-visible:ring-accent/70 focus-visible:ring-offset-2 focus-visible:ring-offset-void",
        "active:scale-[0.98] disabled:pointer-events-none disabled:opacity-40",
        variants[variant],
        sizes[size],
        className,
      )}
      {...rest}
    >
      {loading && <Spinner size={12} className="text-current" />}
      {children}
    </button>
  );
});
