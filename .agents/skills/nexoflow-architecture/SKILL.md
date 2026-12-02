---
name: nexoflow-architecture
description: >-
  Define los límites del monolito modular de NexoFlow, sus 11 módulos de negocio más core,
  contratos entre servicios y registro de decisiones arquitectónicas (ADRs). Usar al diseñar
  nuevas funcionalidades, crear módulos o modificar fronteras entre apps.
---

# Arquitectura Modular de NexoFlow

## Principio rector
NexoFlow es un **monolito modular**. Se prohíben microservicios prematuros, así como el acoplamiento directo entre modelos internos de distintas apps.

## Módulos oficiales
- `apps/core/`: utilidades transversales (multi-tenancy, cifrado, logging, middleware, healthcheck).
- `apps/identity/`: autenticación, usuarios, sesiones, tokens.
- `apps/organizations/`: organizaciones, membresías, roles RBAC.
- `apps/workflows/`: definición, versionado inmutable y validación de flujos.
- `apps/execution/`: motor de ejecución DAG, estados, reintentos, idempotencia.
- `apps/integrations/`: conectores externos, webhooks, credenciales cifradas.
- `apps/intelligence/`: capa agnóstica de IA, prompts y control de consumo.
- `apps/data_engine/`: extracción, transformación, normalización y calidad de datos.
- `apps/audit/`: trazabilidad de acciones y ejecuciones.
- `apps/analytics/`: métricas y reportes operativos.
- `apps/billing/`: planes, límites, cuotas y preparación para facturación.
- `apps/notifications/`: notificaciones del sistema y aprobaciones.

## Reglas de frontera
1. La comunicación entre módulos debe realizarse a través de funciones/clases públicas en `services.py` o `selectors.py`, nunca importando vistas ni manipulando internals de otro módulo.
2. Toda decisión arquitectónica relevante debe documentarse en `docs/decisions/ADR-XXX-titulo.md`.
3. No crear directorios vacíos de módulos que aún no corresponden a la fase actual.
