"""Serializers DRF para conectores, webhooks entrantes y bitácora de entregas."""

from rest_framework import serializers

from apps.integrations.models import (
    Integration,
    IntegrationStatus,
    IntegrationType,
    WebhookDeliveryLog,
    WebhookEndpoint,
)


class IntegrationSerializer(serializers.ModelSerializer):
    """Serializer de lectura de integraciones sin exponer secretos cifrados."""

    secret_keys = serializers.SerializerMethodField()

    class Meta:
        model = Integration
        fields = [
            "id",
            "name",
            "slug",
            "integration_type",
            "status",
            "description",
            "config_json",
            "secret_keys",
            "secret_key_version",
            "last_tested_at",
            "last_test_ok",
            "last_test_message",
            "created_at",
            "updated_at",
        ]

    def get_secret_keys(self, obj: Integration) -> list[str]:
        """Retorna únicamente los nombres de claves cifradas, nunca sus valores."""
        return sorted((obj.encrypted_secrets or {}).keys())


class IntegrationCreateSerializer(serializers.Serializer):
    """Valida el alta de una integración y sus secretos write-only."""

    name = serializers.CharField(max_length=120)
    integration_type = serializers.ChoiceField(choices=IntegrationType.choices)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    config_json = serializers.DictField(required=False, default=dict)
    secrets = serializers.DictField(
        child=serializers.CharField(allow_blank=False),
        required=False,
        default=dict,
        write_only=True,
    )


class IntegrationUpdateSerializer(serializers.Serializer):
    """Valida la actualización parcial de una integración."""

    name = serializers.CharField(max_length=120, required=False)
    status = serializers.ChoiceField(choices=IntegrationStatus.choices, required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    config_json = serializers.DictField(required=False)
    secrets = serializers.DictField(
        child=serializers.CharField(allow_blank=False),
        required=False,
        write_only=True,
    )
    remove_secret_keys = serializers.ListField(
        child=serializers.CharField(max_length=80),
        required=False,
    )


class WebhookEndpointSerializer(serializers.ModelSerializer):
    """Serializer de lectura de endpoints webhook sin exponer el secreto HMAC."""

    workflow_id = serializers.UUIDField(source="workflow.id", read_only=True)
    workflow_name = serializers.CharField(source="workflow.name", read_only=True)
    ingest_url = serializers.SerializerMethodField()

    class Meta:
        model = WebhookEndpoint
        fields = [
            "id",
            "name",
            "workflow_id",
            "workflow_name",
            "public_token",
            "ingest_url",
            "is_active",
            "replay_window_seconds",
            "last_triggered_at",
            "created_at",
        ]

    def get_ingest_url(self, obj: WebhookEndpoint) -> str:
        """Construye la ruta pública de ingesta del webhook."""
        return f"/api/v1/webhooks/organizations/{obj.organization_id}/ingest/{obj.public_token}/"


class WebhookEndpointCreateSerializer(serializers.Serializer):
    """Valida la creación de un endpoint webhook entrante asociado a un workflow."""

    name = serializers.CharField(max_length=120)
    workflow_id = serializers.UUIDField()
    replay_window_seconds = serializers.IntegerField(default=300, min_value=30, max_value=3600)


class WebhookDeliveryLogSerializer(serializers.ModelSerializer):
    """Serializer de bitácora de entregas entrantes y salientes."""

    class Meta:
        model = WebhookDeliveryLog
        fields = [
            "id",
            "direction",
            "delivery_id",
            "target_url",
            "status_code",
            "succeeded",
            "error_message",
            "request_metadata",
            "created_at",
        ]
