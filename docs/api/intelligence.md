# API de AI Intelligence (Fase 7)

## Endpoints por organización

Requieren JWT válido y membresía activa en la organización:

- `GET /api/v1/organizations/<org_id>/intelligence/providers/` (`workflows:read`) — Lista proveedores configurados sin exponer API keys cifradas.
- `POST /api/v1/organizations/<org_id>/intelligence/providers/` (`integrations:manage`) — Registra proveedor (`local_deterministic`, `openai_compatible`, `anthropic`, `gemini`) cifrando la API key con `AES-256-GCM` y presupuesto mensual.
- `DELETE /api/v1/organizations/<org_id>/intelligence/providers/<provider_id>/` (`integrations:manage`) — Elimina un proveedor IA.
- `GET|POST /api/v1/organizations/<org_id>/intelligence/prompts/` (`workflows:read` / `workflows:write`) — Lista o crea versiones inmutables (`v1`, `v2`...) de plantillas de prompt por clave.
- `GET /api/v1/organizations/<org_id>/intelligence/usage/` (`workflows:read`) — Métricas de consumo de tokens, costo estimado USD e inyecciones bloqueadas en los últimos 30 días.
- `POST /api/v1/organizations/<org_id>/intelligence/playground/` (`workflows:execute`) — Ejecuta una tarea estructurada con encapsulación `<untrusted_data>`, defensa contra prompt injection (`400`), control de cuota mensual (`429`) y validación estricta Pydantic (`ClassificationOutput`, `ExtractionOutput`, `SummaryOutput`, `TransformOutput`, `StructuredOutput`).
