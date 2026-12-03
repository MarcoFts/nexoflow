import type { ButtonHTMLAttributes, ReactNode } from "react";

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  loading?: boolean;
  children: ReactNode;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary: "border-white/90 bg-[#FAFAFA] text-[#0B0B0D] font-semibold hover:bg-zinc-200 shadow-xs",
  secondary: "border-white/10 bg-[#18181C] text-zinc-200 hover:border-white/20 hover:bg-[#202026]",
  ghost: "border-transparent bg-transparent text-zinc-300 hover:bg-white/[0.06] hover:text-white",
  danger: "border-red-500/25 bg-red-500/10 text-red-300 hover:bg-red-500/20",
};

/**
 * Botón reutilizable del sistema de diseño NexoFlow con soporte de estado de carga.
 */
export function Button({
  variant = "primary",
  loading = false,
  disabled,
  className = "",
  children,
  ...props
}: ButtonProps) {
  return (
    <button
      disabled={disabled || loading}
      aria-busy={loading}
      className={`inline-flex items-center justify-center gap-2 rounded-md border px-3.5 py-2 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-50 ${VARIANT_CLASSES[variant]} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}
