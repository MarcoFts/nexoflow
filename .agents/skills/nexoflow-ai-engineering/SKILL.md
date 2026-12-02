---
name: nexoflow-ai-engineering
description: >-
  Arquitectura de la capa agnóstica de IA en NexoFlow: BaseAIProvider, versionado de
  prompts, validación de salidas estructuradas con Pydantic/JSON Schema, defensa contra
  prompt injection y seguimiento de costos. Usar al implementar apps/intelligence/.
---

# Ingeniería de IA en NexoFlow

## Principios obligatorios
1. **Desacoplamiento de proveedor:** Toda llamada a modelos pasa por la interfaz `BaseAIProvider` en `apps/intelligence/`. Nunca acoplar lógica de negocio a un SDK específico.
2. **Credenciales en backend:** Las API keys de IA jamás se exponen al frontend ni se registran en logs.
3. **Salidas no confiables:** Toda respuesta de un LLM se trata como entrada no confiable (`untrusted data`) y debe validarse estrictamente contra un esquema Pydantic/JSON Schema antes de continuar el flujo.
4. **Control de acciones sensibles:** La IA nunca ejecuta acciones destructivas, pagos o cambios de permisos sin validación explícita o nodo `Approval`.
5. **Trazabilidad y cuotas:** Registrar tokens consumidos, modelo usado, versión del prompt y costo estimado por `organization_id` respetando límites del plan.
