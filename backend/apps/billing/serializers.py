"""Serializers DRF para suscripciones, planes SaaS y registros de consumo."""

from rest_framework import serializers

from apps.billing.models import PlanTier, Subscription, UsageRecord


class SubscriptionSerializer(serializers.ModelSerializer):
    """Serializer de lectura de suscripción y límites vigentes."""

    plan_display_name = serializers.CharField(source="get_plan_tier_display", read_only=True)

    class Meta:
        model = Subscription
        fields = [
            "id",
            "plan_tier",
            "plan_display_name",
            "status",
            "monthly_price_usd",
            "executions_limit",
            "members_limit",
            "ai_tokens_limit",
            "integrations_limit",
            "billing_email",
            "current_period_start",
            "current_period_end",
            "updated_at",
        ]


class UsageRecordSerializer(serializers.ModelSerializer):
    """Serializer de auditoría de consumo mensual."""

    class Meta:
        model = UsageRecord
        fields = [
            "id",
            "metric_name",
            "quantity",
            "unit_cost_usd",
            "period_label",
            "metadata_json",
            "created_at",
        ]


class ChangePlanSerializer(serializers.Serializer):
    """Valida el cambio de nivel de plan SaaS."""

    plan_tier = serializers.ChoiceField(choices=PlanTier.choices)
    billing_email = serializers.EmailField(required=False, allow_blank=True)
