export type ServiceHealth = "ok" | "error";

export interface SystemHealthResponse {
  status: "ok" | "degraded";
  version: string;
  checks: {
    database: ServiceHealth;
    redis: ServiceHealth;
  };
  observability?: {
    otel_enabled: boolean;
    metrics_endpoint: string;
  };
}
