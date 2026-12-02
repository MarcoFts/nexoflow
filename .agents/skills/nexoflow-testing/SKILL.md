---
name: nexoflow-testing
description: >-
  Estrategia de pruebas automatizadas para NexoFlow con Pytest, Vitest, Testing Library
  y Playwright. Usar al escribir, ejecutar o revisar pruebas unitarias, de integración,
  permisos, multi-tenancy o E2E.
---

# Estrategia de Pruebas de NexoFlow

## Pirámide y herramientas
- **Backend (`pytest` + `pytest-django` + `factory-boy`):** pruebas unitarias, API, permisos RBAC, aislamiento multiempresa, cifrado y concurrencia/idempotencia.
- **Frontend (`vitest` + `@testing-library/react`):** pruebas de componentes, formularios, navegación y estados de carga/error/vacío.
- **E2E (`playwright`):** flujos críticos completos sobre entorno integrado.

## Reglas innegociables
1. Nunca omitir o comentar pruebas para acelerar entregas.
2. Nunca desactivar validaciones de seguridad o esquemas para hacer pasar un test.
3. Nunca usar datos reales de clientes en fixtures o seeds.
4. Reportar siempre el alcance real y el resultado exacto observado tras la última edición.
