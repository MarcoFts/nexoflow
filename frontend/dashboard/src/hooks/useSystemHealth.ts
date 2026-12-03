import { useQuery } from "@tanstack/react-query";
import { fetchSystemHealth } from "@/services/healthService";

/**
 * Hook de TanStack Query para consultar el estado operativo de la plataforma.
 */
export function useSystemHealth() {
  return useQuery({
    queryKey: ["system", "health"],
    queryFn: fetchSystemHealth,
    retry: 1,
    refetchInterval: 30_000,
  });
}
