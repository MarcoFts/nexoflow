import {
  Activity,
  ArrowUpRight,
  CheckCircle2,
  Clock,
  GitBranch,
  History,
  Hourglass,
  RefreshCw,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import { Link } from "react-router";
import { useAuth } from "@/app/AuthContext";
import { Button } from "@/components/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/Card";
import { EmptyState, ErrorAlert, LoadingSkeleton, PageHeader } from "@/components/FeedbackStates";
import { MetricCard } from "@/components/MetricCard";
import { OnboardingOrganizationPage } from "@/features/auth/OnboardingOrganizationPage";
import { useDashboard } from "@/hooks/useDashboard";
import { ApiError } from "@/lib/apiClient";

/**
 * Vista principal (Overview) del Dashboard multi-tenant de NexoFlow.
 */
export function DashboardPage() {
  const { activeOrgId } = useAuth();
  const { data, isLoading, isError, error, refetch, isFetching } = useDashboard(activeOrgId);

  if (!activeOrgId) {
    return <OnboardingOrganizationPage />;
  }

  if (isLoading) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Overview"
          description="Resumen operativo y consumo de recursos de tu organización."
        />
        <LoadingSkeleton label="Cargando métricas del Dashboard..." />
      </div>
    );
  }

  if (isError || !data) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Overview"
          description="Resumen operativo y consumo de recursos de tu organización."
        />
        <ErrorAlert
          message={
            error instanceof ApiError
              ? error.message
              : "No fue posible obtener las métricas de la organización."
          }
          onRetry={() => void refetch()}
        />
      </div>
    );
  }

  const execPct = Math.min(
    100,
    Math.round((data.resource_usage.executions_used / data.resource_usage.executions_limit) * 100),
  );
  const membersPct = Math.min(
    100,
    Math.round((data.resource_usage.active_members / data.resource_usage.members_limit) * 100),
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Overview · ${data.organization.name}`}
        description="Métricas de automatización, consumo del plan y actividad auditada en tiempo real."
        actions={
          <>
            <Link
              to="/workflows"
              className="inline-flex items-center gap-1.5 rounded-md border border-white/10 bg-[#18181C] px-3 py-2 text-xs font-medium text-zinc-200 transition hover:border-white/20 hover:bg-[#202026]"
            >
              Flow Builder
              <ArrowUpRight className="h-3.5 w-3.5 text-orange-400" aria-hidden="true" />
            </Link>
            <Button variant="secondary" onClick={() => void refetch()} loading={isFetching}>
              <RefreshCw
                className={`h-4 w-4 ${isFetching ? "animate-spin" : ""}`}
                aria-hidden="true"
              />
              Actualizar
            </Button>
          </>
        }
      />

      {/* Métricas KPI principales */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <MetricCard
          title="Total de workflows"
          value={data.metrics.total_workflows}
          subtitle="Flujos activos en tu organización"
          icon={<GitBranch className="h-4 w-4" />}
          accent="indigo"
        />
        <MetricCard
          title="Ejecuciones recientes"
          value={data.metrics.recent_executions}
          subtitle="Corridas en los últimos 30 días"
          icon={<Activity className="h-4 w-4" />}
          accent="indigo"
        />
        <MetricCard
          title="Ejecuciones exitosas"
          value={data.metrics.successful_executions}
          subtitle="Procesos completados sin incidencias"
          icon={<CheckCircle2 className="h-4 w-4" />}
          accent="emerald"
        />
        <MetricCard
          title="Ejecuciones fallidas"
          value={data.metrics.failed_executions}
          subtitle="Errores trazados en Execution Center"
          icon={<XCircle className="h-4 w-4" />}
          accent="rose"
        />
        <MetricCard
          title="Procesos pendientes"
          value={data.metrics.pending_approvals}
          subtitle="En cola o esperando aprobación humana"
          icon={<Hourglass className="h-4 w-4" />}
          accent="amber"
        />
        <MetricCard
          title="Tiempo promedio"
          value={`${data.metrics.avg_execution_ms} ms`}
          subtitle="Duración media por ejecución"
          icon={<Clock className="h-4 w-4" />}
          accent="indigo"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        {/* Consumo de recursos */}
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Consumo de recursos</CardTitle>
            <CardDescription>Plan actual: {data.resource_usage.plan}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            <div>
              <div className="mb-1.5 flex items-center justify-between text-xs">
                <span className="text-zinc-300">Ejecuciones mensuales</span>
                <span className="nf-tabular font-mono font-medium text-zinc-200">
                  {data.resource_usage.executions_used} / {data.resource_usage.executions_limit}
                </span>
              </div>
              <div className="h-1.5 overflow-hidden rounded-full bg-white/[0.07]">
                <div
                  className="h-full rounded-full bg-orange-500 transition-all"
                  style={{ width: `${execPct}%` }}
                />
              </div>
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between text-xs">
                <span className="text-zinc-300">Miembros activos</span>
                <span className="nf-tabular font-mono font-medium text-zinc-200">
                  {data.resource_usage.active_members} / {data.resource_usage.members_limit}
                </span>
              </div>
              <div className="h-1.5 overflow-hidden rounded-full bg-white/[0.07]">
                <div
                  className="h-full rounded-full bg-emerald-500 transition-all"
                  style={{ width: `${membersPct}%` }}
                />
              </div>
            </div>

            <div className="flex items-center justify-between rounded-md border border-white/[0.07] bg-[#0B0B0D] px-3 py-2.5 text-xs text-zinc-400">
              <span>Eventos de auditoría (30d)</span>
              <span className="nf-tabular font-mono font-semibold text-zinc-200">
                {data.metrics.audit_events_30d}
              </span>
            </div>
          </CardContent>
        </Card>

        {/* Actividad reciente */}
        <Card className="lg:col-span-3">
          <CardHeader>
            <CardTitle>Actividad reciente</CardTitle>
            <CardDescription>
              Últimos eventos auditados dentro del aislamiento de tu organización.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {data.audit_restricted ? (
              <EmptyState
                icon={<ShieldAlert className="h-5 w-5" />}
                title="Acceso restringido por rol"
                description="Tu rol actual no incluye permisos de lectura sobre el registro de auditoría."
              />
            ) : data.recent_activity.length === 0 ? (
              <EmptyState
                icon={<History className="h-5 w-5" />}
                title="Sin actividad reciente"
                description="Las acciones relevantes de miembros, workflows y seguridad aparecerán aquí."
              />
            ) : (
              <ul className="divide-y divide-white/[0.06]">
                {data.recent_activity.map((event) => (
                  <li key={event.id} className="flex items-start justify-between gap-4 py-2.5">
                    <div className="min-w-0">
                      <p className="truncate font-mono text-xs font-medium text-zinc-200">
                        {event.action}
                      </p>
                      <p className="truncate text-xs text-zinc-500">
                        {event.actor_email ?? "Sistema"} · {event.resource_type || "recurso"}
                      </p>
                    </div>
                    <time className="nf-tabular shrink-0 font-mono text-[11px] text-zinc-500">
                      {new Date(event.created_at).toLocaleString("es-CL")}
                    </time>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
