import type { ReactNode } from "react";

interface MetricCardProps {
  title: string;
  value: string | number;
  subtitle: string;
  icon: ReactNode;
  accent?: "indigo" | "emerald" | "amber" | "rose";
}

const ACCENT_MAP = {
  indigo: "text-orange-400",
  emerald: "text-emerald-400",
  amber: "text-amber-400",
  rose: "text-red-400",
};

/**
 * Tarjeta KPI de alta densidad para métricas operativas del Dashboard.
 */
export function MetricCard({ title, value, subtitle, icon, accent = "indigo" }: MetricCardProps) {
  return (
    <article className="rounded-lg border border-white/[0.08] bg-[#121215] p-5 transition hover:border-white/[0.14]">
      <div className="flex items-center justify-between gap-3">
        <p className="text-[11px] font-medium uppercase tracking-[0.06em] text-zinc-400">{title}</p>
        <span className={`${ACCENT_MAP[accent]} opacity-90`} aria-hidden="true">
          {icon}
        </span>
      </div>
      <p className="nf-tabular mt-2.5 font-mono text-2xl font-semibold tracking-tight text-white">
        {value}
      </p>
      <p className="mt-2 text-xs text-zinc-500">{subtitle}</p>
    </article>
  );
}
