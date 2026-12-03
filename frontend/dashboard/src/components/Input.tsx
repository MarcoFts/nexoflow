import { forwardRef, type InputHTMLAttributes } from "react";

interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  error?: string;
  hint?: string;
}

/**
 * Campo de entrada accesible con etiqueta, descripción y mensaje de error.
 */
export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ label, id, error, hint, className = "", ...props }, ref) => {
    const inputId = id ?? label.toLowerCase().replace(/\s+/g, "-");
    return (
      <div className="space-y-1.5">
        <label htmlFor={inputId} className="block text-xs font-medium text-zinc-300">
          {label}
        </label>
        <input
          ref={ref}
          id={inputId}
          aria-invalid={Boolean(error)}
          className={`w-full rounded-md border bg-[#0B0B0D] px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-500 transition focus:border-orange-500/80 focus:ring-1 focus:ring-orange-500/30 focus:outline-none ${
            error ? "border-red-500/70" : "border-white/10"
          } ${className}`}
          {...props}
        />
        {hint && !error && <p className="text-xs text-zinc-500">{hint}</p>}
        {error && (
          <p role="alert" className="text-xs text-red-400">
            {error}
          </p>
        )}
      </div>
    );
  },
);

Input.displayName = "Input";
