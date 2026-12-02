---
name: nexoflow-workflows
description: >-
  Contratos de grafos DAG, versionado inmutable de WorkflowVersion, los 10 tipos de
  nodos, máquina de estados del Execution Engine y editor visual React Flow. Usar al
  trabajar en apps/workflows/, apps/execution/ o el Flow Builder del frontend.
---

# Workflows y Execution Engine de NexoFlow

## Modelo y versionado
- `Workflow` guarda metadatos; `WorkflowVersion` guarda un grafo JSON inmutable validado antes de ejecutarse.
- Tipos de nodos iniciales: `Trigger`, `HTTP Request`, `Webhook`, `Condition`, `Transform Data`, `AI Processing`, `Send Email`, `Approval`, `Delay`, `End`.
- Cada nodo debe definir contrato explícito de entrada y salida.

## Seguridad de ejecución
- Prohibido `eval()`, `exec()` o código arbitrario de usuarios en `Condition` y `Transform Data`; usar un DSL declarativo con operadores permitidos.
- Estados oficiales: `Pending`, `Running`, `Waiting Approval`, `Completed`, `Failed`, `Cancelled`.
- Aprobaciones humanas (`Approval`) persisten estado `Waiting Approval` y liberan el worker; nunca bloquear un worker Celery esperando respuesta humana.
- Toda ejecución de nodo debe llevar `idempotency_key` para evitar efectos duplicados en reintentos.
