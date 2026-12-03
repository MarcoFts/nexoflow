"""Modelos de organizaciones y membresías multi-tenant."""

from django.conf import settings
from django.db import models

from apps.core.models import OrganizationScopedModel, TimestampedModel
from apps.organizations.rbac import OrganizationRole


class Organization(TimestampedModel):
    """Empresa o espacio de trabajo aislado en NexoFlow."""

    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=80, unique=True)
    is_active = models.BooleanField(default=True, db_index=True)
    settings_json = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.slug})"


class Membership(OrganizationScopedModel):
    """Membresía explícita de un usuario dentro de una organización con su rol RBAC."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memberships",
        db_index=True,
    )
    role = models.CharField(
        max_length=24,
        choices=OrganizationRole.choices,
        default=OrganizationRole.VIEWER,
    )
    is_active = models.BooleanField(default=True)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sent_invitations",
    )

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "user"],
                name="uq_membership_org_user",
            )
        ]
        indexes = [
            models.Index(
                fields=["organization", "role", "is_active"],
                name="idx_membership_org_role_active",
            ),
            models.Index(
                fields=["user", "is_active"],
                name="idx_membership_user_active",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} @ {self.organization_id} [{self.role}]"


class KeyEnvelopeStatus(models.TextChoices):
    """Estados del ciclo de vida de una DEK por organización."""

    ACTIVE = "active", "Activa"
    ROTATED = "rotated", "Rotada"
    REVOKED = "revoked", "Revocada (Crypto-Shredded)"


class OrganizationKeyEnvelope(OrganizationScopedModel):
    """DEK de 256 bits por organización envuelta con el KeyProvider activo (BYOK/KMS)."""

    key_version = models.PositiveIntegerField(default=1)
    kms_provider = models.CharField(max_length=32, default="env")
    kek_key_id = models.CharField(max_length=128)
    wrapped_dek_json = models.JSONField(default=dict)
    status = models.CharField(
        max_length=16,
        choices=KeyEnvelopeStatus.choices,
        default=KeyEnvelopeStatus.ACTIVE,
        db_index=True,
    )
    rotated_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-key_version"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "key_version"],
                name="uq_org_key_envelope_version",
            )
        ]

    def __str__(self) -> str:
        return f"DEK v{self.key_version} @ {self.organization_id} [{self.status}]"


class OrganizationAPIKey(OrganizationScopedModel):
    """API Key máquina-a-máquina con hash SHA-256 y scopes granulares."""

    name = models.CharField(max_length=120)
    key_prefix = models.CharField(max_length=24, db_index=True)
    key_hash = models.CharField(max_length=64, unique=True)
    scopes = models.JSONField(default=list)
    allowed_workflow_ids = models.JSONField(default=list, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_api_keys",
    )
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["organization", "revoked_at"],
                name="idx_apikey_org_revoked",
            )
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.key_prefix}...)"
