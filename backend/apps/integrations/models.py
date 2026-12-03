"""Modelos multi-tenant para conectores, endpoints webhook y bitácora de entregas."""

from django.conf import settings
from django.db import models

from apps.core.models import OrganizationScopedModel


class IntegrationType(models.TextChoices):
    """Tipos de integraciones soportados por la plataforma."""

    REST_API = "rest_api", "REST API"
    WEBHOOK_INBOUND = "webhook_inbound", "Webhook Entrante"
    WEBHOOK_OUTBOUND = "webhook_outbound", "Webhook Saliente"
    SMTP_EMAIL = "smtp_email", "Correo SMTP"


class IntegrationStatus(models.TextChoices):
    """Estados operativos de un conector."""

    ACTIVE = "active", "Activo"
    DISABLED = "disabled", "Deshabilitado"
    ERROR = "error", "Con error"


class WebhookDirection(models.TextChoices):
    """Dirección del tráfico registrado en la bitácora de webhooks."""

    INBOUND = "inbound", "Entrante"
    OUTBOUND = "outbound", "Saliente"


class Integration(OrganizationScopedModel):
    """Conector configurable por organización con credenciales cifradas AES-256-GCM."""

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=120)
    integration_type = models.CharField(
        max_length=32,
        choices=IntegrationType.choices,
        db_index=True,
    )
    status = models.CharField(
        max_length=24,
        choices=IntegrationStatus.choices,
        default=IntegrationStatus.ACTIVE,
        db_index=True,
    )
    description = models.TextField(blank=True, default="")
    config_json = models.JSONField(default=dict, blank=True)
    encrypted_secrets = models.JSONField(default=dict, blank=True)
    secret_key_version = models.CharField(max_length=32, blank=True, default="")
    last_tested_at = models.DateTimeField(null=True, blank=True)
    last_test_ok = models.BooleanField(null=True, blank=True)
    last_test_message = models.CharField(max_length=255, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_integrations",
    )

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "slug"],
                name="uniq_integration_slug_per_org",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "integration_type", "status"],
                name="idx_integ_org_type_status",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.integration_type})"


class WebhookEndpoint(OrganizationScopedModel):
    """Endpoint público firmado con HMAC-SHA256 para disparar un workflow."""

    name = models.CharField(max_length=120)
    workflow = models.ForeignKey(
        "workflows.Workflow",
        on_delete=models.CASCADE,
        related_name="webhook_endpoints",
    )
    public_token = models.CharField(max_length=64, unique=True, db_index=True)
    encrypted_signing_secret = models.JSONField(default=dict)
    is_active = models.BooleanField(default=True, db_index=True)
    replay_window_seconds = models.PositiveIntegerField(default=300)
    last_triggered_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_webhook_endpoints",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["organization", "is_active"],
                name="idx_webhook_org_active",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} -> {self.workflow_id}"


class WebhookDeliveryLog(OrganizationScopedModel):
    """Bitácora de entregas entrantes y salientes para trazabilidad y anti-replay."""

    direction = models.CharField(
        max_length=16,
        choices=WebhookDirection.choices,
        db_index=True,
    )
    webhook_endpoint = models.ForeignKey(
        WebhookEndpoint,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="deliveries",
    )
    integration = models.ForeignKey(
        Integration,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="deliveries",
    )
    delivery_id = models.CharField(max_length=128)
    target_url = models.URLField(max_length=500, blank=True, default="")
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    succeeded = models.BooleanField(default=False, db_index=True)
    error_message = models.CharField(max_length=255, blank=True, default="")
    request_metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "direction", "delivery_id"],
                name="uniq_webhook_delivery_per_org_dir",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "created_at"],
                name="idx_whdeliv_org_created",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.direction}:{self.delivery_id} ({self.status_code})"


class OrganizationEgressRule(OrganizationScopedModel):
    """Regla allowlist de dominio/puerto para el Egress Firewall opt-in de la organización."""

    domain_pattern = models.CharField(max_length=255)
    allowed_ports = models.JSONField(default=list)
    description = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["domain_pattern"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "domain_pattern"],
                name="uq_egress_rule_org_domain",
            )
        ]

    def __str__(self) -> str:
        return f"{self.domain_pattern} ({self.organization_id})"
