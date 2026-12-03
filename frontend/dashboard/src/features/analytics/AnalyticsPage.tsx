import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, BarChart3, CheckCircle2, Clock, RefreshCw, Sparkles } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { Button } from "@/components/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/Card";
import { EmptyState, ErrorAlert, LoadingSkeleton, PageHeader } from "@/components/FeedbackStates";
import { MetricCard } from "@/components/MetricCard";
import { OnboardingOrganizationPage } from "@/features/auth/OnboardingOrganizationPage";
import { ApiError } from "@/lib/apiClient";
import { fetchAnalyticsReport } from "@/services/analyticsService";

const DAY_OPTIONS: (7 | 14 | 30 | 90)[] = [7, 14, 30, 90];

/**
 * Analytics Avanzado: tendencias diarias, latencia por tipo de nodo y consumo operativo.
 */
export function AnalyticsPage() {
  const { activeOrgId } = useAuth();
  const [days, setDays] = useState<7 | 14 | 30 | 90>(30);

  const reportQuery = useQuery({
    queryKey: ["organizations", activeOrgId, "analytics", "report", days],
    queryFn: () => fetchAnalyticsReport(activeOrgId!, days),
    enabled: Boolean(activeOrgId),
  });

  if (!activeOrgId) {
    return <OnboardingOrganizationPage />;
  }

  const report = reportQuery.data;
  const maxDailyTotal = Math.max(1, ...(report?.daily_series.map((point) => point.total) ?? [1]));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Analytics"
        description="Tendencias históricas de ejecuciones, rendimiento por nodo y consumo operativo."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {DAY_OPTIONS.map((opt) => (
              <button
                key={opt}
                type="button"
                onClick={() => setDays(opt)}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                  days === opt
                    ? "border-indigo-500/50 bg-indigo-500/15 text-indigo-200"
                    : "border-slate-800 bg-slate-900 text-slate-400 hover:border-slate-700 hover:text-slate-200"
                }`}
              >
                {opt}d
              </button>
            ))}
            <Button
              variant="secondary"
              onClick={() => void reportQuery.refetch()}
              loading={reportQuery.isFetching}
            >
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
              Actualizar
            </Button>
          </div>
        }
      />

      {reportQuery.isLoading ? (
        <LoadingSkeleton label="Generando analítica operativa..." />
      ) : reportQuery.isError || !report ? (
        <ErrorAlert
          message={
            reportQuery.error instanceof ApiError
              ? reportQuery.error.message
              : "No se pudo cargar el reporte de analítica."
          }
          onRetry={() => void reportQuery.refetch()}
        />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              title={`Ejecuciones (${report.period_days}d)`}
              value={report.kpis.total_executions}
              subtitle={`${report.kpis.completed_executions} completadas · ${report.kpis.failed_executions} fallidas`}
              icon={<Activity className="h-4 w-4" aria-hidden="true" />}
            />
            <MetricCard
              title="Tasa de éxito"
              value={`${report.kpis.success_rate_pct}%`}
              subtitle={`Canceladas: ${report.kpis.cancelled_executions}`}
              icon={<CheckCircle2 className="h-4 w-4" aria-hidden="true" />}
            />
            <MetricCard
              title="Latencia media"
              value={`${report.kpis.avg_execution_ms} ms`}
              subtitle={`Calidad Data Engine: ${report.kpis.data_avg_quality_score}%`}
              icon={<Clock className="h-4 w-4" aria-hidden="true" />}
            />
            <MetricCard
              title="Consumo IA"
              value={report.kpis.ai_total_tokens}
              subtitle={`Costo estimado: $${report.kpis.ai_total_cost_usd}`}
              icon={<Sparkles className="h-4 w-4" aria-hidden="true" />}
            />
          </div>

          {/* Serie diaria */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <BarChart3 className="h-4 w-4 text-indigo-400" aria-hidden="true" />
                Tendencia diaria de ejecuciones
              </CardTitle>
              <CardDescription>
                Volumen total diario en los últimos {report.period_days} días.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {report.daily_series.length === 0 ? (
                <EmptyState
                  icon={<BarChart3 className="h-5 w-5" />}
                  title="Sin ejecuciones en el período"
                  description="Ejecuta workflows para visualizar tendencias diarias aquí."
                />
              ) : (
                <div className="space-y-2.5">
                  {report.daily_series.map((point) => {
                    const widthPct = Math.max(6, Math.round((point.total / maxDailyTotal) * 100));
                    return (
                      <div
                        key={point.date}
                        className="grid items-center gap-3 text-xs sm:grid-cols-6"
                      >
                        <span className="font-mono text-slate-400">{point.date}</span>
                        <div className="sm:col-span-4">
                          <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-800">
                            <div
                              className="h-full rounded-full bg-indigo-500"
                              style={{ width: `${widthPct}%` }}
                            />
                          </div>
                        </div>
                        <span className="text-right text-slate-300">
                          {point.completed}/{point.total} OK ({point.avg_duration_ms} ms)
                        </span>
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Rendimiento por nodo y Top Workflows */}
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Rendimiento por tipo de nodo</CardTitle>
                <CardDescription>Latencia promedio y máxima por etapa del DAG.</CardDescription>
              </CardHeader>
              <CardContent>
                {report.node_performance.length === 0 ? (
                  <p className="text-xs text-slate-400">Sin nodos ejecutados en el período.</p>
                ) : (
                  <ul className="divide-y divide-slate-800 text-xs">
                    {report.node_performance.map((row) => (
                      <li key={row.node_type} className="flex items-center justify-between py-2.5">
                        <span className="font-semibold text-white">{row.node_type}</span>
                        <span className="text-slate-300">
                          {row.runs} corridas · {row.avg_duration_ms} ms media (máx{" "}
                          {row.max_duration_ms} ms)
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Top Workflows</CardTitle>
                <CardDescription>Flujos con mayor volumen operativo.</CardDescription>
              </CardHeader>
              <CardContent>
                {report.top_workflows.length === 0 ? (
                  <p className="text-xs text-slate-400">Sin workflows ejecutados en el período.</p>
                ) : (
                  <ul className="divide-y divide-slate-800 text-xs">
                    {report.top_workflows.map((wf) => (
                      <li
                        key={wf.workflow_name}
                        className="flex items-center justify-between py-2.5"
                      >
                        <span className="font-semibold text-white">{wf.workflow_name}</span>
                        <span className="text-slate-300">
                          {wf.runs} ejecuciones · {wf.completed} OK / {wf.failed} fallidas
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
