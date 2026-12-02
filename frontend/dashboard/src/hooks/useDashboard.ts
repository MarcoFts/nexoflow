import { useQuery } from "@tanstack/react-query";
import { fetchDashboard } from "@/services/organizationService";

/**
 * Hook de TanStack Query para consultar métricas y actividad del Dashboard por organización.
 */
export function useDashboard(orgId: string | null) {
  return useQuery({
    queryKey: ["organizations", orgId, "dashboard"],
    queryFn: () => fetchDashboard(orgId!),
    enabled: Boolean(orgId),
    retry: 1,
  });
}
