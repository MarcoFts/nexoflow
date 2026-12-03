"""Serializers DRF para proveedores IA, prompts versionados y consumo."""

from decimal import Decimal

from rest_framework import serializers

from apps.intelligence.models import (
    AIProviderConfig,
    AIProviderType,
    AITaskType,
    AIUsageLog,
    PromptTemplate,
)
from apps.intelligence.schemas import OUTPUT_SCHEMA_REGISTRY


class AIProviderConfigSerializer(serializers.ModelSerializer):
    """Serializer de lectura de proveedores IA sin exponer API keys cifradas."""

    has_api_key = serializers.SerializerMethodField()

    class Meta:
        model = AIProviderConfig
        fields = [
            "id",
            "name",
            "provider_type",
            "model_name",
            "endpoint_url",
            "has_api_key",
            "secret_key_version",
            "is_default",
            "is_active",
            "monthly_token_budget",
            "monthly_cost_limit_usd",
            "created_at",
        ]

    def get_has_api_key(self, obj: AIProviderConfig) -> bool:
        """Indica si el proveedor tiene credencial cifrada almacenada."""
        return bool(obj.encrypted_api_key)


class AIProviderCreateSerializer(serializers.Serializer):
    """Valida el registro de un proveedor IA con API key write-only."""

    name = serializers.CharField(max_length=120)
    provider_type = serializers.ChoiceField(
        choices=AIProviderType.choices,
        default=AIProviderType.LOCAL_DETERMINISTIC,
    )
    model_name = serializers.CharField(max_length=120, default="nexoflow-structured-v1")
    endpoint_url = serializers.URLField(required=False, allow_blank=True, default="")
    api_key = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
        write_only=True,
    )
    is_default = serializers.BooleanField(default=False)
    monthly_token_budget = serializers.IntegerField(
        default=500000, min_value=100, max_value=50000000
    )
    monthly_cost_limit_usd = serializers.DecimalField(
        max_digits=10,
        decimal_places=4,
        default=Decimal("25.0000"),
        min_value=Decimal("0.0100"),
    )


class PromptTemplateSerializer(serializers.ModelSerializer):
    """Serializer de lectura de plantillas de prompt versionadas."""

    class Meta:
        model = PromptTemplate
        fields = [
            "id",
            "key",
            "name",
            "task_type",
            "version",
            "system_prompt",
            "user_prompt_template",
            "output_schema_name",
            "is_active",
            "created_at",
        ]


class PromptTemplateCreateSerializer(serializers.Serializer):
    """Valida la creación de una nueva versión inmutable de prompt."""

    key = serializers.SlugField(max_length=100)
    name = serializers.CharField(max_length=120)
    task_type = serializers.ChoiceField(choices=AITaskType.choices, default=AITaskType.EXTRACT)
    system_prompt = serializers.CharField(min_length=5)
    user_prompt_template = serializers.CharField(min_length=5)
    output_schema_name = serializers.ChoiceField(
        choices=sorted(OUTPUT_SCHEMA_REGISTRY.keys()),
        default="StructuredOutput",
    )


class AIUsageLogSerializer(serializers.ModelSerializer):
    """Serializer de auditoría y costos de ejecuciones IA."""

    class Meta:
        model = AIUsageLog
        fields = [
            "id",
            "task_type",
            "provider_type",
            "model_name",
            "prompt_key",
            "prompt_version",
            "input_tokens",
            "output_tokens",
            "total_tokens",
            "estimated_cost_usd",
            "latency_ms",
            "succeeded",
            "injection_detected",
            "error_message",
            "created_at",
        ]


class AIPlaygroundSerializer(serializers.Serializer):
    """Valida solicitudes de prueba estructurada desde AI Intelligence Studio."""

    task_type = serializers.ChoiceField(choices=AITaskType.choices, default=AITaskType.EXTRACT)
    text = serializers.CharField(min_length=1, max_length=16000)
    prompt_template_key = serializers.SlugField(max_length=100, default="default_extract")
    output_schema_name = serializers.ChoiceField(
        choices=sorted(OUTPUT_SCHEMA_REGISTRY.keys()),
        default="StructuredOutput",
    )
    provider_id = serializers.UUIDField(required=False, allow_null=True)
    variables = serializers.DictField(required=False, default=dict)
