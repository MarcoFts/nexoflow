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
