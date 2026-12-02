# Arquitectura Frontend de NexoFlow (Fase 3)

## 1. Organización Modular (`frontend/dashboard/src/`)

- `app/`: `App.tsx` (enrutamiento protegido y público) y `AuthContext.tsx` (sesión en memoria + organización activa).
- `components/`: sistema de diseño reutilizable (`Button`, `Card`, `Input`, `MetricCard`, `FeedbackStates`, `OrganizationSwitcher`, `StatusBadge`).
- `layouts/`: `AppShell.tsx` con la navegación oficial de los 10 módulos (`Overview`, `Workflows`, `Executions`, `Integrations`, `AI Intelligence`, `Data Engine`, `Analytics`, `Team & Members`, `Settings`, `Billing`).
- `features/`: módulos funcionales (`auth/`, `dashboard/`, `team/`, `settings/`, `system/`, `placeholders/`).
- `services/` y `hooks/`: llamadas HTTP tipadas y caché/reintentos mediante TanStack Query.

## 2. Seguridad de Sesión en el Cliente

- El `access_token` JWT vive **exclusivamente en memoria** (`apiClient.ts`) y se restaura al recargar mediante `GET /api/v1/auth/csrf/` + `POST /api/v1/auth/refresh/` con cookie `HttpOnly`.
- Toda petición mutante (`POST`, `PATCH`, `PUT`, `DELETE`) adjunta automáticamente la cabecera `X-CSRFToken` leída desde `csrftoken`.
