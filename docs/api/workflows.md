# API de Workflows y Flow Builder (Fase 4)

Todos los endpoints están acotados por organización (`/api/v1/organizations/<uuid:org_id>/workflows/`), validan membresía + RBAC en backend y operan bajo contexto PostgreSQL RLS (`tenant_transaction`).

## 1. Endpoints de Workflows

| Método | Ruta | Permiso RBAC | Descripción |
|---|---|---|---|
| `GET` | `.../workflows/node-types/` | `workflows:read` | Catálogo oficial de los 10 tipos de nodos y contratos I/O |
| `GET` | `.../workflows/` | `workflows:read` | Lista workflows de la organización |
| `POST` | `.../workflows/` | `workflows:write` | Crea workflow y su versión inicial inmutable `v1` |
| `GET` | `.../workflows/<uuid:workflow_id>/` | `workflows:read` | Detalle del workflow y su última versión |
| `PATCH` | `.../workflows/<uuid:workflow_id>/` | `workflows:write` | Actualiza metadatos o estado (`active` exige última versión válida) |
| `DELETE` | `.../workflows/<uuid:workflow_id>/` | `workflows:write` | Archiva el workflow conservando su historial inmutable |
| `GET` | `.../workflows/<uuid:workflow_id>/versions/` | `workflows:read` | Lista historial inmutable de versiones |
| `POST` | `.../workflows/<uuid:workflow_id>/versions/` | `workflows:write` | Valida el grafo y guarda nueva versión inmutable |
| `POST` | `.../workflows/<uuid:workflow_id>/validate/` | `workflows:read` | Valida estructura DAG, aciclicidad y esquemas Pydantic |

## 2. Los 10 Tipos Iniciales de Nodos

`trigger`, `http_request`, `webhook`, `condition`, `transform_data`, `ai_processing`, `send_email`, `approval`, `delay`, `end`.

Los nodos `condition` y `transform_data` utilizan exclusivamente operadores y mapeos declarativos validados por Pydantic (prohibido `eval`/`exec`).
