# Registro de Cambios (CHANGELOG)

Todos los cambios relevantes de NexoFlow se documentan en este archivo siguiendo el formato *Keep a Changelog*.

## [No publicado] — Rediseño Carbon & Signal Ember y Fix Vite/Docker

### Corregido
- Configuración de `vite.config.ts` con `watch.usePolling` para entornos Docker sobre Windows, evitando cachés antiguas y añadiendo ruta comodín en `App.tsx`.

### Cambiado
- Rediseño integral del sistema visual de `frontend/dashboard/` a **Carbon & Signal Ember** (`#0B0B0D`, `#F97316`, `Space Grotesk` + `IBM Plex Sans` + `JetBrains Mono`), emblema propio `BrandMark`, navegación agrupada con Command Palette (`Ctrl+K`) y layout asimétrico `AuthSplitLayout` en `/login`, `/register` y `/forgot-password`.
- Documentación del sistema de diseño en [design-system.md](docs/development/design-system.md).

## [1.0.0] — Fase 10: Hardening, Observabilidad, Pruebas E2E y Release de Producción

### Añadido
- Backend `apps/core/`: `SecurityHeadersMiddleware` (`Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store` en rutas sensibles), sondas `GET /api/v1/live/` y `GET /api/v1/ready/`, y comando de auditoría `python manage.py verify_rls` sobre las 17 tablas multi-tenant con RLS forzado.
- Hardening de `config/settings/prod.py` (validación fail-fast de `ALLOWED_HOSTS` y anillo de claves `EnvKeyProvider`, `AnonRateThrottle`/`UserRateThrottle`, `SECURE_SSL_REDIRECT`, `SECURE_REFERRER_POLICY`) e `infrastructure/docker/frontend/nginx.conf` (`server_tokens off`, proxy `/api/` y cabeceras en activos estáticos).
- Frontend: code-splitting por módulo con `React.lazy` + `Suspense` en `App.tsx` y eliminación de `ModulePlaceholderPage`.
- Prueba integral end-to-end [test_e2e_platform_flow.py](backend/tests/test_e2e_platform_flow.py) recorriendo los 11 módulos y runbook de producción en [production-runbook.md](docs/operations/production-runbook.md).

## [No publicado] — Fase 9: Analytics Avanzado y Billing SaaS

### Añadido
- Backend `apps/billing/`: modelos `Subscription` y `UsageRecord` con PostgreSQL RLS (`0002_enable_rls`), catálogo de planes (`Starter`, `Growth`, `Enterprise`), cambio de plan auditado, instantáneas de consumo mensual y conexión de cuotas reales al Dashboard.
- Backend `apps/analytics/`: endpoint `GET /api/v1/organizations/<uuid:org_id>/analytics/report/` con serie diaria, rendimiento por tipo de nodo, Top Workflows y consumo IA/Data Engine.
- Frontend `AnalyticsPage` (`/analytics`) y `BillingPage` (`/billing`) conectadas en `App.tsx`.
- Pruebas (`test_analytics_and_billing.py`, `AnalyticsAndBillingPages.test.tsx`) y documentación en [analytics-and-billing.md](docs/api/analytics-and-billing.md).

## [No publicado] — Fase 8: Data Engine y Aprobaciones Humanas

### Añadido
- Backend `apps/data_engine/`: modelos `DataPipeline` y `DataPipelineRun` con PostgreSQL RLS (`0002_enable_rls`), procesador declarativo sin `eval`/`exec` (`normalize_email`, `mask_pii`, `to_number`, `required`, `type_check`, `min_value`, `quality_score`) y conexión opcional por `pipeline_id` en nodos `Transform Data`.
- Backend `apps/notifications/`: modelos `ApprovalRequest` y `Notification` con PostgreSQL RLS (`0002_enable_rls`), creación automática al pausar un nodo `Approval` en `waiting_approval`, validación jerárquica de rol (`operator` / `admin` / `owner`) y reanudación idempotente del grafo DAG en Celery al aprobar.
- Frontend `DataEnginePage` (`/data-engine`): centro de aprobaciones Human-in-the-Loop, notificaciones operativas y constructor/ejecutor de pipelines de calidad de datos.
- Pruebas (`test_data_engine_and_approvals.py`, `DataEnginePage.test.tsx`) y documentación en [data-engine-and-approvals.md](docs/api/data-engine-and-approvals.md).

## [No publicado] — Fase 7: AI Intelligence y Gobernanza LLM

### Añadido
- Backend `apps/intelligence/`: capa agnóstica `BaseAIProvider` (`LocalDeterministicAIProvider` y `OpenAICompatibleHTTPSProvider` con protección SSRF), modelos `AIProviderConfig`, `PromptTemplate` (versionado inmutable por clave) y `AIUsageLog` con PostgreSQL RLS (`0002_enable_rls`).
- Guardrails contra prompt injection (`<untrusted_data>`), validación estricta de salidas con esquemas Pydantic v2 y control de cuotas mensuales de tokens/costo USD.
- Conexión real del nodo `AI Processing` en `apps/execution/engine.py`.
- Frontend `IntelligencePage` (`/intelligence`): AI Playground, gestión de prompts versionados, proveedores IA y métricas de consumo/seguridad.
- Pruebas (`test_intelligence.py`, `IntelligencePage.test.tsx`) y documentación en [intelligence.md](docs/api/intelligence.md).

## [No publicado] — Fase 6: Integrations y Conectores Seguros

### Añadido
- Backend `apps/integrations/`: modelos `Integration`, `WebhookEndpoint` y `WebhookDeliveryLog` con PostgreSQL RLS (`0002_enable_rls`), cifrado autenticado `AES-256-GCM` con AAD multi-tenant y rotación de claves, protección SSRF estricta con pinning de IP TLS y verificación de webhooks HMAC-SHA256 con ventana anti-replay.
- Conexión real de nodos `HTTP Request`, `Webhook` y `Send Email` en `apps/execution/engine.py` mediante `apps/integrations/connectors.py`.
- Frontend `IntegrationsPage` (`/integrations`): gestión de conectores cifrados, pruebas de conectividad, rotación de secretos, endpoints webhook entrantes HMAC e historial de entregas.
- Pruebas (`test_integrations.py`, `IntegrationsPage.test.tsx`) y documentación en [integrations.md](docs/api/integrations.md).

## [No publicado] — Fase 5: Execution Engine y Execution Center

### Añadido
- Backend `apps/execution/`: modelos `WorkflowExecution` y `NodeExecution` con PostgreSQL RLS (`0002_enable_rls`), motor DAG seguro sin `eval`/`exec` con evaluación declarativa de `Condition` y `Transform Data`, idempotencia por petición y por nodo, pausas `waiting_approval`, cancelación, reintentos y tarea Celery `execution.execute_workflow`.
- Métricas reales de ejecuciones y duración media conectadas en `apps/analytics/`.
- Frontend `ExecutionsPage` (Execution Center con filtros, trazabilidad por nodo, Cancelar y Reintentar) y botón **Ejecutar** en `FlowBuilderPage`.
- Pruebas (`test_execution.py`, `ExecutionsPage.test.tsx`) y documentación en [executions.md](docs/api/executions.md).

## [No publicado] — Fase 4: Workflows y Flow Builder

### Añadido
- Backend `apps/workflows/`: modelos `Workflow` y `WorkflowVersion` inmutable con aislamiento PostgreSQL RLS (`0002_enable_rls`), catálogo de los 10 tipos de nodos con esquemas Pydantic v2 declarativos (sin `eval`/`exec`), validador DAG (algoritmo de Kahn, alcanzabilidad desde `Trigger`, validación de contratos) y endpoints versionados.
- Integración de `total_workflows` real en `apps/analytics/`.
- Frontend: `@xyflow/react@13.0.3`, listado `WorkflowsListPage` y editor visual `FlowBuilderPage` con paleta de 10 nodos, inspector de parámetros/variables/historial, validación DAG en vivo y guardado de versiones inmutables.
- Pruebas automatizadas (`test_workflows.py`, `WorkflowsPage.test.tsx`) y documentación en [workflows.md](docs/api/workflows.md).

## [No publicado] — Fase 3: Dashboard y Experiencia Base

### Añadido
- Backend `apps/analytics/`: endpoint `GET /api/v1/organizations/<uuid:org_id>/dashboard/` con métricas del tenant, consumo de recursos y actividad reciente filtrada por RBAC y contexto RLS.
- Frontend `AuthContext` + `apiClient` con `access_token` en memoria, restauración silenciosa por cookie `HttpOnly` y envío automático de `X-CSRFToken`.
- Sistema de diseño base (`Button`, `Card`, `Input`, `MetricCard`, `FeedbackStates`, `OrganizationSwitcher`) y `AppShell` SaaS responsive con los 10 módulos de navegación oficiales.
- Vistas de autenticación (`Login`, `Register`, `ForgotPassword`), onboarding de organización, `Overview` conectado a datos reales, `Team & Members` y `Settings` (sesiones + salud de infraestructura).
- Pruebas unitarias y de integración (`test_analytics_dashboard.py`, `LoginPage.test.tsx`, `DashboardPage.test.tsx`, `AppShellNavigation.test.tsx`).

## [No publicado] — Fase 2: Identidad y Organizaciones

### Añadido
- Módulo `apps/identity/`: modelo `User` por correo, registro con verificación de correo, login con protección contra fuerza bruta, sesiones `UserSession` con expiración absoluta de 30 días, JWT de acceso (15 min) + cookie `HttpOnly` refresh rotativa (7 días) con detección de replay, protección CSRF explícita y recuperación de contraseña.
- Módulo `apps/organizations/`: modelos `Organization` y `Membership`, RBAC de 6 roles (`Platform Admin`, `Owner`, `Admin`, `Developer`, `Operator`, `Viewer`), protección del último `Owner` y validación backend anti-IDOR.
- Módulo `apps/audit/` y `apps/core/rls.py`: modelo `AuditLog` con sanitización automática de secretos y políticas PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY`) activadas en migración `audit.0003_enable_rls`.
- Pruebas automatizadas de identidad, RBAC, aislamiento multiempresa y RLS real en PostgreSQL.
- Documentación de API en [auth-and-organizations.md](docs/api/auth-and-organizations.md).

## [No publicado] — Fase 1: Fundamentos e Infraestructura

### Añadido
- Estructura base de monolito modular (`backend/apps/core/` y `frontend/dashboard/`).
- Backend con Python 3.12, Django 5.2.20, DRF 3.18.3, drf-spectacular 0.30.0 y Celery 5.7.0.
- Endpoint `/api/v1/health/` con verificación real de PostgreSQL y Redis + trazabilidad `X-Correlation-ID`.
- Utilidades transversales de multi-tenancy transaccional (`tenant_transaction`), cifrado autenticado `AES-256-GCM` con rotación de claves y logging JSON con redacción de secretos.
- Frontend inicial con React 19, TypeScript estricto, Vite, Tailwind CSS v4 y TanStack Query.
- Entornos Docker separados para desarrollo (`docker-compose.yml`), producción (`docker-compose.prod.yml`) y pruebas (`docker-compose.test.yml`).
- Pipeline CI inicial en GitHub Actions y documentación base (ADRs, guías de Docker y desarrollo).
- Ecosistema de Skills en `.agents/skills/` con registro auditado.
