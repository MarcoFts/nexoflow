import type { ReactNode } from "react";

interface MetricCardProps {
  title: string;
  value: string | number;
  subtitle: string;
  icon: ReactNode;
  accent?: "indigo" | "emerald" | "amber" | "rose";
}

const ACCENT_MAP = {
  indigo: "bg-indigo-500/10 text-indigo-400 ring-indigo-500/20",
  emerald: "bg-emerald-500/10 text-emerald-400 ring-emerald-500/20",
  amber: "bg-amber-500/10 text-amber-400 ring-amber-500/20",
  rose: "bg-rose-500/10 text-rose-400 ring-rose-500/20",
};

/**
 * Tarjeta KPI estandarizada para métricas operativas del Dashboard.
 */
export function MetricCard({ title, value, subtitle, icon, accent = "indigo" }: MetricCardProps) {
  return (
    <article className="rounded-xl border border-slate-800/90 bg-slate-900/60 p-5 transition hover:border-slate-700/80">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-medium text-slate-400">{title}</p>
          <p className="mt-2 text-2xl font-semibold tracking-tight text-white">{value}</p>
        </div>
        <div
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ring-1 ${ACCENT_MAP[accent]}`}
          aria-hidden="true"
        >
          {icon}
        </div>
      </div>
      <p className="mt-3 text-xs text-slate-500">{subtitle}</p>
    </article>
  );
}
