"""Servicios de suscripciones, catálogo de planes y medición de cuotas SaaS."""

from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.services import record_audit_event
from apps.billing.models import PlanTier, Subscription, SubscriptionStatus, UsageRecord
from apps.core.tenancy import tenant_transaction
from apps.execution.models import WorkflowExecution
from apps.integrations.models import Integration
from apps.intelligence.models import AIUsageLog
from apps.organizations.models import Membership

PLAN_CATALOG: dict[str, dict[str, Any]] = {
    PlanTier.STARTER: {
        "tier": PlanTier.STARTER,
        "display_name": "Starter",
        "monthly_price_usd": Decimal("0.00"),
        "executions_limit": 1000,
        "members_limit": 25,
        "ai_tokens_limit": 500000,
        "integrations_limit": 10,
        "description": "Plan base para equipos iniciando automatización.",
    },
    PlanTier.GROWTH: {
        "tier": PlanTier.GROWTH,
        "display_name": "Growth",
        "monthly_price_usd": Decimal("79.00"),
        "executions_limit": 25000,
        "members_limit": 100,
        "ai_tokens_limit": 5000000,
        "integrations_limit": 50,
        "description": "Escala operativa con mayor cuota de ejecuciones, IA y conectores.",
    },
    PlanTier.ENTERPRISE: {
        "tier": PlanTier.ENTERPRISE,
        "display_name": "Enterprise",
        "monthly_price_usd": Decimal("299.00"),
        "executions_limit": 250000,
        "members_limit": 500,
        "ai_tokens_limit": 50000000,
        "integrations_limit": 500,
        "description": "Gobernanza avanzada, SLA dedicado y límites corporativos.",
    },
}


def get_or_create_subscription(organization) -> Subscription:
    """Obtiene la suscripción vigente de la organización o inicializa Starter."""
    with tenant_transaction(organization.id):
        sub = Subscription.objects.for_organization(organization.id).first()
        if sub is not None:
            return sub
        now = timezone.now()
        starter = PLAN_CATALOG[PlanTier.STARTER]
        return Subscription.objects.create(
            organization=organization,
            plan_tier=PlanTier.STARTER,
            status=SubscriptionStatus.ACTIVE,
            monthly_price_usd=starter["monthly_price_usd"],
            executions_limit=starter["executions_limit"],
            members_limit=starter["members_limit"],
            ai_tokens_limit=starter["ai_tokens_limit"],
            integrations_limit=starter["integrations_limit"],
            current_period_start=now,
            current_period_end=now + timedelta(days=30),
        )


def get_current_usage_metrics(organization) -> dict[str, Any]:
    """Calcula el consumo actual del mes calendario en ejecuciones, IA, miembros y conectores."""
    month_start = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    with tenant_transaction(organization.id):
        executions_used = (
            WorkflowExecution.objects.for_organization(organization.id)
            .filter(created_at__gte=month_start)
            .count()
        )
        active_members = (
            Membership.objects.for_organization(organization.id).filter(is_active=True).count()
        )
        ai_agg = (
            AIUsageLog.objects.for_organization(organization.id)
            .filter(created_at__gte=month_start, succeeded=True)
            .aggregate(tokens=Sum("total_tokens"), cost=Sum("estimated_cost_usd"))
        )
        integrations_used = Integration.objects.for_organization(organization.id).count()

    return {
        "executions_used": executions_used,
        "active_members": active_members,
        "ai_tokens_used": ai_agg["tokens"] or 0,
        "ai_cost_usd": f"{(ai_agg['cost'] or Decimal('0')):.6f}",
        "integrations_used": integrations_used,
    }


def get_billing_overview(organization) -> dict[str, Any]:
    """Retorna suscripción, métricas frente a cuotas, catálogo y últimos registros."""
    subscription = get_or_create_subscription(organization)
    usage = get_current_usage_metrics(organization)
    with tenant_transaction(organization.id):
        records = list(
            UsageRecord.objects.for_organization(organization.id).order_by("-created_at")[:25]
        )

    plans = [
        {
            "tier": str(item["tier"]),
            "display_name": item["display_name"],
            "monthly_price_usd": f"{item['monthly_price_usd']:.2f}",
            "executions_limit": item["executions_limit"],
            "members_limit": item["members_limit"],
            "ai_tokens_limit": item["ai_tokens_limit"],
            "integrations_limit": item["integrations_limit"],
            "description": item["description"],
        }
        for item in PLAN_CATALOG.values()
    ]
    return {
        "subscription": subscription,
        "usage": usage,
        "plans": plans,
        "usage_records": records,
    }


def change_subscription_plan(
    *,
    organization,
    actor,
    plan_tier: str,
    billing_email: str | None = None,
) -> Subscription:
    """Actualiza el plan y límites de cuota de la organización de forma auditada."""
    if plan_tier not in PLAN_CATALOG:
        raise ValidationError({"plan_tier": f"Plan no soportado: {plan_tier}"})

    spec = PLAN_CATALOG[plan_tier]
    sub = get_or_create_subscription(organization)
    now = timezone.now()

    with tenant_transaction(organization.id):
        old_tier = sub.plan_tier
        sub.plan_tier = plan_tier
        sub.status = SubscriptionStatus.ACTIVE
        sub.monthly_price_usd = spec["monthly_price_usd"]
        sub.executions_limit = spec["executions_limit"]
        sub.members_limit = spec["members_limit"]
        sub.ai_tokens_limit = spec["ai_tokens_limit"]
        sub.integrations_limit = spec["integrations_limit"]
        if billing_email is not None:
            sub.billing_email = billing_email.strip()
        sub.updated_by = actor
        sub.save()

        UsageRecord.objects.create(
            organization=organization,
            metric_name="plan_change",
            quantity=1,
            unit_cost_usd=spec["monthly_price_usd"],
            period_label=now.strftime("%Y-%m"),
            metadata_json={"from_tier": old_tier, "to_tier": plan_tier},
        )
        record_audit_event(
            "billing.plan_changed",
            organization=organization,
            actor=actor,
            resource_type="subscription",
            resource_id=str(sub.id),
            metadata={"from_tier": old_tier, "to_tier": plan_tier},
        )
        return sub


def create_monthly_usage_snapshot(*, organization, actor) -> list[UsageRecord]:
    """Registra una instantánea auditable del consumo mensual actual."""
    usage = get_current_usage_metrics(organization)
    period = timezone.now().strftime("%Y-%m")
    items = [
        ("executions", usage["executions_used"], Decimal("0.000000")),
        ("ai_tokens", usage["ai_tokens_used"], Decimal(usage["ai_cost_usd"])),
        ("active_members", usage["active_members"], Decimal("0.000000")),
        ("integrations", usage["integrations_used"], Decimal("0.000000")),
    ]
    created: list[UsageRecord] = []
    with tenant_transaction(organization.id):
        for metric_name, qty, cost in items:
            created.append(
                UsageRecord.objects.create(
                    organization=organization,
                    metric_name=metric_name,
                    quantity=qty,
                    unit_cost_usd=cost,
                    period_label=period,
                )
            )
        record_audit_event(
            "billing.snapshot_recorded",
            organization=organization,
            actor=actor,
            resource_type="billing",
            resource_id=period,
            metadata={"period": period, "executions": usage["executions_used"]},
        )
    return created
