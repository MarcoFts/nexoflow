# API de Integraciones y Webhooks HMAC (Fase 6)

## Endpoints por organización

Requieren JWT válido y membresía activa (`integrations:read` para lectura, `integrations:manage` para escritura/pruebas/rotación).

- `GET /api/v1/organizations/<org_id>/integrations/` — Lista conectores (sin exponer secretos cifrados; solo `secret_keys` y `secret_key_version`).
- `POST /api/v1/organizations/<org_id>/integrations/` — Crea un conector (`rest_api`, `webhook_inbound`, `webhook_outbound`, `smtp_email`) cifrando sus credenciales con `AES-256-GCM` y AAD por organización.
- `GET|PATCH|DELETE /api/v1/organizations/<org_id>/integrations/<integration_id>/` — Consulta, actualiza o elimina un conector.
- `POST /api/v1/organizations/<org_id>/integrations/<integration_id>/test/` — Ejecuta prueba de conectividad con validación anti-SSRF.
- `POST /api/v1/organizations/<org_id>/integrations/<integration_id>/rotate-secrets/` — Recifra los secretos hacia `NEXOFLOW_ACTIVE_KEY_ID`.
- `GET|POST /api/v1/organizations/<org_id>/integrations/webhooks/` — Lista o crea endpoints webhook entrantes (devuelve `signing_secret` una única vez).
- `DELETE /api/v1/organizations/<org_id>/integrations/webhooks/<endpoint_id>/` — Elimina un endpoint webhook.
- `POST /api/v1/organizations/<org_id>/integrations/webhooks/<endpoint_id>/rotate-secret/` — Rota el secreto HMAC-SHA256.
- `GET /api/v1/organizations/<org_id>/integrations/webhooks/deliveries/` — Bitácora reciente de entregas entrantes y salientes.

## Ingesta pública HMAC-SHA256

- `POST /api/v1/webhooks/organizations/<org_id>/ingest/<public_token>/`
  - Cabeceras obligatorias:
    - `X-NexoFlow-Timestamp`: época Unix en segundos (ventana anti-replay configurable, por defecto `300s`).
    - `X-NexoFlow-Delivery`: identificador único de entrega (`<= 128` caracteres).
    - `X-NexoFlow-Signature`: `v1=<hmac_sha256_hex>` sobre `"{timestamp}.{delivery_id}.{raw_body}"`.
  - Respuestas: `202 Accepted` (ejecución idempotente encolada), `401 Unauthorized` (firma o timestamp inválido), `409 Conflict` (replay detectado).
