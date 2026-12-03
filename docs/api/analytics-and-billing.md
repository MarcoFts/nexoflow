# API de Analytics Avanzado y Billing SaaS (Fase 9)

## Analytics (`/api/v1/organizations/<org_id>/analytics/`)

- `GET /api/v1/organizations/<org_id>/analytics/report/?days=7|14|30|90` (`org:read`) — Retorna KPIs agregados (`success_rate_pct`, `avg_execution_ms`, `ai_total_tokens`, `ai_total_cost_usd`, `data_avg_quality_score`), serie diaria (`daily_series`), latencia por tipo de nodo (`node_performance`), `top_workflows` y `quota_usage`.

## Billing (`/api/v1/organizations/<org_id>/billing/`)

- `GET /api/v1/organizations/<org_id>/billing/` (`org:read`) — Retorna la suscripción vigente (`Starter`, `Growth`, `Enterprise`), métricas del mes en curso frente a las cuotas, catálogo de planes y últimos `UsageRecord`.
- `POST /api/v1/organizations/<org_id>/billing/plan/` (`org:update`) — Cambia el plan de la organización (`starter`, `growth`, `enterprise`) actualizando sus límites de cuota y registrando `AuditLog`.
- `POST /api/v1/organizations/<org_id>/billing/snapshot/` (`org:update`) — Registra una instantánea auditable del consumo mensual en `UsageRecord`.
