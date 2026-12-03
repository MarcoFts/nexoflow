import { apiRequest } from "@/lib/apiClient";
import type { AnalyticsReportResponse } from "@/types/analytics";

/**
 * Obtiene reportes históricos de ejecuciones, rendimiento por nodo y consumo.
 */
export function fetchAnalyticsReport(
  orgId: string,
  days: 7 | 14 | 30 | 90 = 30,
): Promise<AnalyticsReportResponse> {
  return apiRequest<AnalyticsReportResponse>(
    `/organizations/${orgId}/analytics/report/?days=${days}`,
  );
}
