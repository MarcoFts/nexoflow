# Registro de Skills de NexoFlow

Este documento mantiene el inventario oficial, procedencia, auditoría y ciclo de vida de todas las Skills utilizadas por los agentes de Antigravity en NexoFlow.

## 1. Skills globales reutilizadas (sin duplicar)

| Skill | Origen | Licencia | Estado | Uso principal |
|---|---|---|---|---|
| `supabase-postgres-best-practices` | `supabase/agent-skills` (instalada en entorno global) | MIT | Activa | Optimización PostgreSQL, índices, RLS y consultas |
| `uv` | Plugin `chemistry` (instalado en entorno global) | — | Activa | Gestión de entornos Python |

## 2. Skills personalizadas de NexoFlow (`.agents/skills/nexoflow-*`)

| Skill | Agente responsable | Objetivo |
|---|---|---|
| `nexoflow-architecture` | Planner | Límites del monolito modular, `services.py` y ADRs |
| `nexoflow-backend` | Backend Agent | Django 5.2.20, DRF 3.18.3, `/api/v1/`, Celery 5.7.0 |
| `nexoflow-frontend` | Frontend Agent | React 19, TypeScript estricto, Tailwind v4, TanStack Query |
| `nexoflow-docker` | DevOps Agent | Dockerfiles multi-stage, separación dev/prod/test, seguridad |
| `nexoflow-database` | Backend / DevOps | Migraciones seguras, roles DB y RLS transaccional |
| `nexoflow-security` | Security Agent | OWASP ASVS, JWT+CSRF, SSRF guard, cifrado AES-256-GCM |
| `nexoflow-multitenancy` | Backend / Security | `OrganizationScopedModel`, 6 roles RBAC, `tenant_transaction` |
| `nexoflow-workflows` | Backend / Frontend | Esquema DAG `WorkflowVersion`, 10 nodos, idempotencia |
| `nexoflow-ai-engineering` | Backend / AI | `BaseAIProvider`, validación Pydantic, defensa prompt injection |
| `nexoflow-testing` | QA Agent | Pytest, Vitest, Testing Library, Playwright E2E |
| `nexoflow-code-review` | Planner / Security | Checklist de PRs, Conventional Commits en español |
| `nexoflow-documentation` | Technical Writer / Planner | ADRs, OpenAPI, `CHANGELOG.md`, informes Sección 21 |

## 3. Skills externas auditadas y vendoreadas (solo Markdown)

| Skill | Repositorio origen | Commit SHA fijado | Licencia | Fecha de auditoría |
|---|---|---|---|---|
| `redis-core` | `redis/agent-skills` | `74708dab4b3f81a9845803c3f642a4f7d443af69` | MIT | 2026-12-02 |
| `redis-connections` | `redis/agent-skills` | `74708dab4b3f81a9845803c3f642a4f7d443af69` | MIT | 2026-12-02 |
| `redis-security` | `redis/agent-skills` | `74708dab4b3f81a9845803c3f642a4f7d443af69` | MIT | 2026-12-02 |
| `owasp-security` | `agamm/claude-code-owasp` | `1ae29cb22518560e3625d77f2ae64f61647d9201` | MIT | 2026-12-02 |

## 4. Procedimiento de mantenimiento y retiro

1. **Revisión periódica:** Al cierre de cada fase (o mensualmente) revisar si existen actualizaciones upstream en los repositorios vendoreados o cambios de versión en el stack de NexoFlow.
2. **Actualización controlada:** Nunca ejecutar scripts instaladores remotos sin leerlos; descargar Markdown en revisión, auditar línea por línea, actualizar el commit SHA en este registro y abrir PR.
3. **Retiro inmediato:** Si una skill introduce reglas incompatibles, duplicidad o riesgo de seguridad, eliminar su carpeta de `.agents/skills/` y registrar el motivo en `CHANGELOG.md`.
