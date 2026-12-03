import { apiRequest } from "@/lib/apiClient";
import type {
  BillingOverviewResponse,
  PlanTier,
  SubscriptionItem,
  UsageRecordItem,
} from "@/types/billing";

/**
 * Obtiene suscripción activa, uso frente a cuotas y catálogo de planes SaaS.
 */
export function fetchBillingOverview(orgId: string): Promise<BillingOverviewResponse> {
  return apiRequest<BillingOverviewResponse>(`/organizations/${orgId}/billing/`);
}

/**
 * Cambia el plan SaaS de la organización y actualiza sus cuotas.
 */
export function changeSubscriptionPlan(
  orgId: string,
  payload: { plan_tier: PlanTier; billing_email?: string },
): Promise<{ subscription: SubscriptionItem }> {
  return apiRequest<{ subscription: SubscriptionItem }>(`/organizations/${orgId}/billing/plan/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/**
 * Registra una instantánea auditable del consumo mensual actual.
 */
export function createBillingSnapshot(
  orgId: string,
): Promise<{ usage_records: UsageRecordItem[] }> {
  return apiRequest<{ usage_records: UsageRecordItem[] }>(
    `/organizations/${orgId}/billing/snapshot/`,
    {
      method: "POST",
      body: JSON.stringify({}),
    },
  );
}
