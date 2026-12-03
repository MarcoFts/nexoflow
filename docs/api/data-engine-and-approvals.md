# API de Data Engine, Aprobaciones Humanas y Notificaciones (Fase 8)

## Data Engine (`/api/v1/organizations/<org_id>/data-engine/`)

- `GET|POST /pipelines/` (`workflows:read` / `workflows:write`) — Lista o crea pipelines declarativos (`trim`, `lower`, `upper`, `collapse_whitespace`, `normalize_email`, `to_number`, `to_boolean`, `default_value`, `mask_pii`, `rename`) y reglas de calidad (`required`, `type_check`, `min_value`, `max_value`, `allowed_values`, `max_length`).
- `DELETE /pipelines/<pipeline_id>/` (`workflows:write`) — Elimina un pipeline de la organización.
- `POST /pipelines/<pipeline_id>/run/` (`workflows:execute`) — Procesa un lote de hasta 200 registros y retorna `quality_score`, registros normalizados e incidencias.
- `GET /runs/` (`workflows:read`) — Historial reciente de corridas de calidad de datos.

## Notificaciones y Aprobaciones (`/api/v1/organizations/<org_id>/notifications/`)

- `GET /` (`org:read`) — Lista las últimas 50 notificaciones operativas o de aprobación.
- `POST /<notification_id>/read/` (`org:read`) — Marca una notificación como leída.
- `GET /approvals/` (`workflows:read`) — Lista solicitudes de aprobación humana (`?status=pending`).
- `POST /approvals/<approval_id>/decide/` (`approvals:decide`) — Aprueba (`approved`) o rechaza (`rejected`) verificando la jerarquía de `required_role`. Al aprobar, marca el nodo `Approval` como `completed` y re-encola `execution.execute_workflow` para reanudar el DAG sin duplicar nodos previos.
