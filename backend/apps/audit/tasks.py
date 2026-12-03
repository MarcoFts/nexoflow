"""Tareas asíncronas de exportación de eventos de auditoría hacia SIEM externos."""

import json
import uuid

from celery import shared_task
from django.utils import timezone

from apps.audit.models import AuditLog, SIEMExportConfig, SIEMFormat
from apps.core.crypto import EncryptedPayload, EnvKeyProvider, TenantSecretCipher
from apps.core.tenancy import tenant_transaction
from apps.integrations.hmac_auth import sign_webhook_payload
from apps.integrations.ssrf import safe_https_request


def _format_siem_payload(entry: AuditLog, siem_format: str) -> dict:
    """Construye el cuerpo JSON según el formato SIEM configurado."""
    base_event = {
        "id": str(entry.id),
        "organization_id": str(entry.organization_id) if entry.organization_id else None,
        "sequence_number": entry.sequence_number,
        "prev_hash": entry.prev_hash,
        "entry_hash": entry.entry_hash,
        "action": entry.action,
        "resource_type": entry.resource_type,
        "resource_id": entry.resource_id,
        "correlation_id": entry.correlation_id,
        "metadata": entry.metadata,
        "created_at": entry.created_at.isoformat(),
    }
    if siem_format == SIEMFormat.SPLUNK_HEC:
        return {"sourcetype": "nexoflow:audit", "event": base_event}
    if siem_format == SIEMFormat.DATADOG:
        return {"ddsource": "nexoflow", "service": "audit", "message": base_event}
    return base_event


@shared_task(
    bind=True,
    name="audit.export_siem_event",
    max_retries=2,
    acks_late=True,
    soft_time_limit=30,
    time_limit=45,
)
def export_siem_event_task(self, organization_id: str, audit_log_id: str) -> int:
    """Envía un evento de auditoría firmado con HMAC hacia los conectores SIEM activos."""
    with tenant_transaction(organization_id):
        entry = AuditLog.objects.filter(id=audit_log_id, organization_id=organization_id).first()
        if entry is None:
            return 0
        configs = list(
            SIEMExportConfig.objects.for_organization(organization_id).filter(is_active=True)
        )
        if not configs:
            return 0

        cipher = TenantSecretCipher(EnvKeyProvider.from_env())
        delivered = 0
        for cfg in configs:
            try:
                secret = cipher.decrypt(
                    EncryptedPayload.from_dict(cfg.encrypted_signing_secret),
                    organization_id=str(organization_id),
                    record_id=str(cfg.id),
                    field_name="siem_signing_secret",
                )
                raw_body = json.dumps(_format_siem_payload(entry, cfg.siem_format)).encode("utf-8")
                headers = {"Content-Type": "application/json"}
                headers.update(
                    sign_webhook_payload(
                        secret=secret,
                        raw_body=raw_body,
                        delivery_id=str(uuid.uuid4()),
                    )
                )
                response = safe_https_request(
                    method="POST",
                    url=cfg.endpoint_url,
                    headers=headers,
                    body=raw_body,
                    timeout_seconds=10,
                    organization_id=str(organization_id),
                )
                if 200 <= response.status_code < 400:
                    cfg.last_exported_at = timezone.now()
                    cfg.last_error = ""
                    delivered += 1
                else:
                    cfg.last_error = f"HTTP {response.status_code}"
            except Exception as exc:  # noqa: BLE001
                cfg.last_error = str(exc)[:500]
            cfg.save(update_fields=["last_exported_at", "last_error", "updated_at"])
        return delivered
