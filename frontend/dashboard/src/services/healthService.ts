import { apiRequest } from "@/lib/apiClient";
import type { SystemHealthResponse } from "@/types/health";

/**
 * Obtiene el estado agregado del backend, PostgreSQL y Redis.
 */
export function fetchSystemHealth(): Promise<SystemHealthResponse> {
  return apiRequest<SystemHealthResponse>("/health/");
}
