import type { ReactNode } from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { Button } from "@/components/Button";

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description: string;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4 border-b border-white/[0.06] pb-5">
      <div>
        <h1 className="font-display text-2xl font-semibold tracking-[-0.025em] text-white">
          {title}
        </h1>
        <p className="mt-1 text-sm text-zinc-400">{description}</p>
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}

export function LoadingSkeleton({ label = "Cargando información..." }: { label?: string }) {
  return (
    <div role="status" aria-live="polite" className="space-y-4">
      <span className="sr-only">{label}</span>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[1, 2, 3, 4].map((item) => (
          <div
            key={item}
            className="h-28 animate-pulse rounded-lg border border-white/[0.06] bg-[#121215]"
          />
        ))}
      </div>
      <div className="h-48 animate-pulse rounded-lg border border-white/[0.06] bg-[#121215]" />
    </div>
  );
}

export function ErrorAlert({
  title = "No se pudo cargar la información",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-red-500/25 bg-red-500/10 p-4"
    >
      <div className="flex items-center gap-3 text-red-200">
        <AlertTriangle className="h-5 w-5 shrink-0 text-red-400" aria-hidden="true" />
        <div>
          <p className="text-sm font-medium">{title}</p>
          <p className="text-xs text-red-300/80">{message}</p>
        </div>
      </div>
      {onRetry && (
        <Button variant="secondary" onClick={onRetry}>
          <RefreshCw className="h-4 w-4" aria-hidden="true" />
          Reintentar
        </Button>
      )}
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-white/10 bg-[#121215]/60 px-6 py-10 text-center">
      <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-lg border border-white/10 bg-[#18181C] text-zinc-400">
        {icon}
      </div>
      <p className="text-sm font-medium text-zinc-200">{title}</p>
      <p className="mt-1 max-w-md text-xs text-zinc-400">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
