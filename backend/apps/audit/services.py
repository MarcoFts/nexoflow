"""Servicios de registro de auditoría con sanitización obligatoria de secretos."""

from typing import Any

from apps.audit.models import AuditLog
from apps.core.logging import redact_value
from apps.core.middleware import get_correlation_id


def record_audit_event(
    action: str,
    *,
    organization=None,
    actor=None,
    resource_type: str = "",
    resource_id: str = "",
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    """Registra un evento de auditoría redactando automáticamente claves sensibles."""
    safe_metadata = redact_value(metadata or {})
    return AuditLog.objects.create(
        organization=organization,
        actor=actor,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id else "",
        correlation_id=get_correlation_id() or "",
        metadata=safe_metadata,
    )
