interface StatusBadgeProps {
  status: "ok" | "degraded" | "error" | "loading";
  label?: string;
}

const STYLES: Record<StatusBadgeProps["status"], string> = {
  ok: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  degraded: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  error: "border-rose-500/30 bg-rose-500/10 text-rose-300",
  loading: "border-slate-700 bg-slate-800/60 text-slate-300",
};

const DEFAULT_LABELS: Record<StatusBadgeProps["status"], string> = {
  ok: "Operativo",
  degraded: "Degradado",
  error: "Sin conexión",
  loading: "Verificando",
};

/**
 * Indicador visual compacto del estado de un servicio o subsistema.
 */
export function StatusBadge({ status, label }: StatusBadgeProps) {
  return (
    <span
      role="status"
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${STYLES[status]}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true" />
      {label ?? DEFAULT_LABELS[status]}
    </span>
  );
}
