"""Modelos de trazabilidad y registro de auditoría en NexoFlow."""

from django.conf import settings
from django.db import models

from apps.core.models import OrganizationScopedModel, TimestampedModel


class AuditLog(TimestampedModel):
    """Registro inmutable y criptográficamente encadenado de auditoría por organización."""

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
    sequence_number = models.BigIntegerField(default=0, db_index=True)
    prev_hash = models.CharField(max_length=64, blank=True, default="")
    entry_hash = models.CharField(max_length=64, blank=True, default="", db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "-created_at"], name="idx_audit_org_created"),
            models.Index(fields=["action", "-created_at"], name="idx_audit_action_created"),
            models.Index(fields=["organization", "sequence_number"], name="idx_audit_org_seq"),
        ]

    def __str__(self) -> str:
        return f"{self.action} ({self.created_at.isoformat()})"


class SIEMFormat(models.TextChoices):
    """Formatos de exportación hacia plataformas SIEM externas."""

    JSON = "json", "JSON Webhook"
    SPLUNK_HEC = "splunk_hec", "Splunk HEC"
    DATADOG = "datadog", "Datadog Logs"


class SIEMExportConfig(OrganizationScopedModel):
    """Configuración de exportación asíncrona firmada HMAC hacia SIEM externo."""

    name = models.CharField(max_length=120)
    endpoint_url = models.URLField(max_length=500)
    encrypted_signing_secret = models.JSONField(default=dict)
    siem_format = models.CharField(
        max_length=24,
        choices=SIEMFormat.choices,
        default=SIEMFormat.JSON,
    )
    is_active = models.BooleanField(default=True, db_index=True)
    last_exported_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"],
                name="uq_siem_export_org_name",
            )
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.siem_format})"
