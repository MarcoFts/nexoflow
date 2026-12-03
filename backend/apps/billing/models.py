"""Modelos multi-tenant para planes SaaS, suscripciones y registros de consumo."""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import OrganizationScopedModel


class PlanTier(models.TextChoices):
    """Niveles comerciales de suscripción disponibles en NexoFlow."""

    STARTER = "starter", "Starter"
    GROWTH = "growth", "Growth"
    ENTERPRISE = "enterprise", "Enterprise"


class SubscriptionStatus(models.TextChoices):
    """Estados operativos de una suscripción de organización."""

    ACTIVE = "active", "Activa"
    TRIALING = "trialing", "En prueba"
    PAST_DUE = "past_due", "Vencida"
    CANCELLED = "cancelled", "Cancelada"


class Subscription(OrganizationScopedModel):
    """Suscripción y límites de cuota vigentes por organización."""

    plan_tier = models.CharField(
        max_length=24,
        choices=PlanTier.choices,
        default=PlanTier.STARTER,
        db_index=True,
    )
    status = models.CharField(
        max_length=24,
        choices=SubscriptionStatus.choices,
        default=SubscriptionStatus.ACTIVE,
        db_index=True,
    )
    monthly_price_usd = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    executions_limit = models.PositiveIntegerField(default=1000)
    members_limit = models.PositiveIntegerField(default=25)
    ai_tokens_limit = models.PositiveIntegerField(default=500000)
    integrations_limit = models.PositiveIntegerField(default=10)
    billing_email = models.EmailField(blank=True, default="")
    current_period_start = models.DateTimeField(default=timezone.now)
    current_period_end = models.DateTimeField()
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_subscriptions",
    )

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization"],
                name="uniq_subscription_per_org",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.organization_id}:{self.plan_tier} ({self.status})"


class UsageRecord(OrganizationScopedModel):
    """Auditoría de consumo mensual y cambios de plan por organización."""

    metric_name = models.CharField(max_length=48, db_index=True)
    quantity = models.PositiveIntegerField(default=0)
    unit_cost_usd = models.DecimalField(
        max_digits=10,
        decimal_places=6,
        default=Decimal("0.000000"),
    )
    period_label = models.CharField(max_length=16, db_index=True)
    metadata_json = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["organization", "period_label", "metric_name"],
                name="idx_usage_org_period_metric",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.period_label} {self.metric_name}={self.quantity}"
