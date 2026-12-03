"""Modelos de trazabilidad y registro de auditoría en NexoFlow."""

from django.conf import settings
from django.db import models

from apps.core.models import TimestampedModel


class AuditLog(TimestampedModel):
    """Registro inmutable de acciones relevantes de seguridad, identidad y organización."""

    organization = models.ForeignKey(
        "organizations.Organization",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="audit_logs",
        db_index=True,
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_logs",
        db_index=True,
    )
    action = models.CharField(max_length=100, db_index=True)
    resource_type = models.CharField(max_length=64, blank=True)
    resource_id = models.CharField(max_length=64, blank=True)
    correlation_id = models.CharField(max_length=64, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "-created_at"], name="idx_audit_org_created"),
            models.Index(fields=["action", "-created_at"], name="idx_audit_action_created"),
        ]

    def __str__(self) -> str:
        return f"{self.action} ({self.created_at.isoformat()})"
