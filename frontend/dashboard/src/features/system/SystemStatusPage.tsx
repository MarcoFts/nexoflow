import { AlertTriangle, Database, RefreshCw, Server, Zap } from "lucide-react";
import { StatusBadge } from "@/components/StatusBadge";
import { useSystemHealth } from "@/hooks/useSystemHealth";

/**
 * Vista de verificación inicial de plataforma (API Django, PostgreSQL y Redis).
 */
export function SystemStatusPage() {
  const { data, isLoading, isError, refetch, isFetching } = useSystemHealth();

  return (
    <section aria-labelledby="system-status-heading" className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1
            id="system-status-heading"
            className="text-2xl font-semibold tracking-tight text-white"
          >
            Estado de la Plataforma
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Verificación en tiempo real de los servicios base del entorno NexoFlow.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void refetch()}
          disabled={isFetching}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm font-medium text-slate-200 transition hover:border-slate-600 hover:bg-slate-800 disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${isFetching ? "animate-spin" : ""}`} aria-hidden="true" />
          Actualizar estado
        </button>
      </div>

      {isLoading && (
        <div
          role="status"
          aria-live="polite"
          className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 text-sm text-slate-300"
        >
          Verificando conectividad con la API de NexoFlow...
        </div>
      )}

      {isError && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-rose-500/30 bg-rose-500/10 p-5"
        >
          <div className="flex items-center gap-3 text-rose-200">
            <AlertTriangle className="h-5 w-5 shrink-0 text-rose-400" aria-hidden="true" />
            <div>
              <p className="text-sm font-medium">No fue posible conectar con el backend</p>
              <p className="text-xs text-rose-300/80">
                Verifica que los contenedores de Docker estén levantados y saludables.
              </p>
            </div>
          </div>
          <StatusBadge status="error" />
        </div>
      )}

      {data && (
        <div className="grid gap-4 sm:grid-cols-3">
          <article className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-slate-300">
                <Server className="h-4 w-4 text-indigo-400" aria-hidden="true" />
                <h2 className="text-sm font-medium">Backend API</h2>
              </div>
              <StatusBadge status={data.status} />
            </div>
            <p className="mt-3 text-xs text-slate-400">Versión: {data.version}</p>
          </article>

          <article className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-slate-300">
                <Database className="h-4 w-4 text-indigo-400" aria-hidden="true" />
                <h2 className="text-sm font-medium">PostgreSQL 16</h2>
              </div>
              <StatusBadge status={data.checks.database} />
            </div>
            <p className="mt-3 text-xs text-slate-400">Aislamiento multi-tenant RLS listo</p>
          </article>

          <article className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-slate-300">
                <Zap className="h-4 w-4 text-indigo-400" aria-hidden="true" />
                <h2 className="text-sm font-medium">Redis 7</h2>
              </div>
              <StatusBadge status={data.checks.redis} />
            </div>
            <p className="mt-3 text-xs text-slate-400">Broker Celery y caché operativos</p>
          </article>
        </div>
      )}
    </section>
  );
}
