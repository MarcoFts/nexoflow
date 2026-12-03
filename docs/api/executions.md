# API del Execution Engine y Execution Center (Fase 5)

Todas las ejecuciones se aíslan por organización (`HasOrganizationPermission` + PostgreSQL RLS) y se procesan de forma asíncrona en Celery (`apps/execution/tasks.py`).

## 1. Endpoints de Ejecución

| Método | Ruta | Permiso RBAC | Descripción |
|---|---|---|---|
| `POST` | `/api/v1/organizations/<uuid:org_id>/workflows/<uuid:workflow_id>/execute/` | `workflows:execute` | Inicia ejecución idempotente (`idempotency_key` o cabecera `Idempotency-Key`) |
| `GET` | `/api/v1/organizations/<uuid:org_id>/executions/` | `workflows:read` | Lista ejecuciones con filtros `?status=` y `?workflow_id=` |
| `GET` | `/api/v1/organizations/<uuid:org_id>/executions/<uuid:execution_id>/` | `workflows:read` | Detalle de ejecución y línea de tiempo `node_executions` |
| `POST` | `/api/v1/organizations/<uuid:org_id>/executions/<uuid:execution_id>/cancel/` | `workflows:execute` | Cancela ejecuciones en `pending`, `running` o `waiting_approval` |
| `POST` | `/api/v1/organizations/<uuid:org_id>/executions/<uuid:execution_id>/retry/` | `workflows:execute` | Reintenta ejecuciones en `failed` sin re-ejecutar nodos `completed` |

## 2. Estados Oficiales
`pending`, `running`, `waiting_approval`, `completed`, `failed`, `cancelled`.
