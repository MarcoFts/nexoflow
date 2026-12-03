import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Camera, CheckCircle2, CreditCard, RefreshCw } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { Button } from "@/components/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/Card";
import { ErrorAlert, LoadingSkeleton, PageHeader } from "@/components/FeedbackStates";
import { Input } from "@/components/Input";
import { StatusBadge } from "@/components/StatusBadge";
import { OnboardingOrganizationPage } from "@/features/auth/OnboardingOrganizationPage";
import { ApiError } from "@/lib/apiClient";
import {
  changeSubscriptionPlan,
  createBillingSnapshot,
  fetchBillingOverview,
} from "@/services/billingService";
import type { PlanTier } from "@/types/billing";

function QuotaBar({ label, used, limit }: { label: string; used: number; limit: number }) {
  const pct = limit > 0 ? Math.min(100, Math.round((used / limit) * 100)) : 0;
  return (
    <div className="space-y-1.5 text-xs">
      <div className="flex items-center justify-between text-slate-300">
        <span>{label}</span>
        <span className="font-mono">
          {used.toLocaleString()} / {limit.toLocaleString()} ({pct}%)
        </span>
      </div>
      <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
        <div
          className={`h-full rounded-full ${pct >= 90 ? "bg-amber-400" : "bg-indigo-500"}`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

/**
 * Billing SaaS: gestión de planes, límites de cuota y auditoría de consumo mensual.
 */
export function BillingPage() {
  const { activeOrgId } = useAuth();
  const queryClient = useQueryClient();

  const [billingEmail, setBillingEmail] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  const billingQuery = useQuery({
    queryKey: ["organizations", activeOrgId, "billing"],
    queryFn: () => fetchBillingOverview(activeOrgId!),
    enabled: Boolean(activeOrgId),
  });

  const refreshAll = async () => {
    await queryClient.invalidateQueries({ queryKey: ["organizations", activeOrgId] });
  };

  const changePlanMutation = useMutation({
    mutationFn: (planTier: PlanTier) =>
      changeSubscriptionPlan(activeOrgId!, {
        plan_tier: planTier,
        billing_email: billingEmail.trim() || undefined,
      }),
    onSuccess: async (data) => {
      setActionError(null);
      setActionSuccess(
        `Plan actualizado a ${data.subscription.plan_display_name} ($${data.subscription.monthly_price_usd}/mes).`,
      );
      await refreshAll();
    },
    onError: (err) => {
      setActionSuccess(null);
      setActionError(err instanceof ApiError ? err.message : "No se pudo actualizar el plan.");
    },
  });

  const snapshotMutation = useMutation({
    mutationFn: () => createBillingSnapshot(activeOrgId!),
    onSuccess: async () => {
      setActionError(null);
      setActionSuccess("Corte mensual de consumo registrado en auditoría.");
      await refreshAll();
    },
    onError: (err) => {
      setActionSuccess(null);
      setActionError(
        err instanceof ApiError ? err.message : "No se pudo registrar el corte mensual.",
      );
    },
  });

  if (!activeOrgId) {
    return <OnboardingOrganizationPage />;
  }

  const overview = billingQuery.data;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Billing"
        description="Planes SaaS, límites de cuota y auditoría de consumo mensual por organización."
        actions={
          <div className="flex gap-2">
            <Button
              variant="secondary"
              onClick={() => snapshotMutation.mutate()}
              loading={snapshotMutation.isPending}
            >
              <Camera className="h-4 w-4" aria-hidden="true" />
              Registrar corte mensual
            </Button>
            <Button
              variant="secondary"
              onClick={() => void billingQuery.refetch()}
              loading={billingQuery.isFetching}
            >
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
              Actualizar
            </Button>
          </div>
        }
      />

      {actionError && <ErrorAlert title="Operación rechazada" message={actionError} />}

      {actionSuccess && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-200"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" aria-hidden="true" />
          <span>{actionSuccess}</span>
        </div>
      )}

      {billingQuery.isLoading ? (
        <LoadingSkeleton label="Cargando suscripción y cuotas..." />
      ) : billingQuery.isError || !overview ? (
        <ErrorAlert
          message={
            billingQuery.error instanceof ApiError
              ? billingQuery.error.message
              : "No se pudo cargar la información de facturación."
          }
          onRetry={() => void billingQuery.refetch()}
        />
      ) : (
        <>
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <CardTitle className="flex items-center gap-2">
                      <CreditCard className="h-4 w-4 text-indigo-400" aria-hidden="true" />
                      Plan actual: {overview.subscription.plan_display_name}
                    </CardTitle>
                    <CardDescription>
                      ${overview.subscription.monthly_price_usd} USD / mes
                    </CardDescription>
                  </div>
                  <StatusBadge status="ok" label={overview.subscription.status} />
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                <Input
                  label="Correo de facturación (opcional)"
                  type="email"
                  placeholder={overview.subscription.billing_email || "finanzas@empresa.com"}
                  value={billingEmail}
                  onChange={(e) => setBillingEmail(e.target.value)}
                />
                <QuotaBar
                  label="Ejecuciones mensuales"
                  used={overview.usage.executions_used}
                  limit={overview.subscription.executions_limit}
                />
                <QuotaBar
                  label="Tokens IA mensuales"
                  used={overview.usage.ai_tokens_used}
                  limit={overview.subscription.ai_tokens_limit}
                />
                <QuotaBar
                  label="Miembros activos"
                  used={overview.usage.active_members}
                  limit={overview.subscription.members_limit}
                />
                <QuotaBar
                  label="Integraciones"
                  used={overview.usage.integrations_used}
                  limit={overview.subscription.integrations_limit}
                />
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Registros recientes de consumo</CardTitle>
                <CardDescription>Cortes mensuales y eventos de cambio de plan.</CardDescription>
              </CardHeader>
              <CardContent>
                {overview.usage_records.length === 0 ? (
                  <p className="text-xs text-slate-400">
                    Sin cortes registrados todavía. Usa &quot;Registrar corte mensual&quot;.
                  </p>
                ) : (
                  <ul className="divide-y divide-slate-800 text-xs">
                    {overview.usage_records.slice(0, 8).map((rec) => (
                      <li key={rec.id} className="flex items-center justify-between py-2.5">
                        <span className="font-mono text-white">
                          [{rec.period_label}] {rec.metric_name}
                        </span>
                        <span className="text-slate-300">
                          {rec.quantity.toLocaleString()} · ${rec.unit_cost_usd}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            {overview.plans.map((plan) => {
              const isCurrent = plan.tier === overview.subscription.plan_tier;
              return (
                <Card key={plan.tier}>
                  <CardHeader>
                    <div className="flex items-center justify-between">
                      <CardTitle>{plan.display_name}</CardTitle>
                      {isCurrent && <StatusBadge status="ok" label="Actual" />}
                    </div>
                    <CardDescription>${plan.monthly_price_usd} USD / mes</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-3 text-xs text-slate-300">
                    <p>{plan.description}</p>
                    <ul className="space-y-1 text-slate-400">
                      <li>• {plan.executions_limit.toLocaleString()} ejecuciones/mes</li>
                      <li>• {plan.ai_tokens_limit.toLocaleString()} tokens IA/mes</li>
                      <li>
                        • {plan.members_limit} miembros · {plan.integrations_limit} integraciones
                      </li>
                    </ul>
                    <Button
                      variant={isCurrent ? "secondary" : "primary"}
                      disabled={isCurrent}
                      loading={changePlanMutation.isPending}
                      onClick={() => changePlanMutation.mutate(plan.tier)}
                    >
                      {isCurrent ? "Plan activo" : `Cambiar a ${plan.display_name}`}
                    </Button>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}
