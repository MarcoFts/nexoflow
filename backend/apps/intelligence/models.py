"""Modelos multi-tenant para proveedores IA, prompts versionados y consumo."""

from decimal import Decimal

from django.conf import settings
from django.db import models

from apps.core.models import OrganizationScopedModel


class AIProviderType(models.TextChoices):
    """Proveedores de modelos soportados por la capa agnóstica."""

    LOCAL_DETERMINISTIC = "local_deterministic", "Local Determinista"
    OPENAI_COMPATIBLE = "openai_compatible", "OpenAI Compatible"
    ANTHROPIC = "anthropic", "Anthropic"
    GEMINI = "gemini", "Google Gemini"


class AITaskType(models.TextChoices):
    """Tipos de tareas estructuradas soportadas en nodos AI Processing."""

    CLASSIFY = "classify", "Clasificar"
    EXTRACT = "extract", "Extraer"
    SUMMARIZE = "summarize", "Resumir"
    TRANSFORM = "transform", "Transformar"


class PIIProtectionMode(models.TextChoices):
    """Modos de protección PII antes de enviar datos a modelos LLM."""

    OFF = "off", "Desactivado"
    MASK_IRREVERSIBLE = "mask_irreversible", "Enmascaramiento Irreversible"
    VAULT_REVERSIBLE = "vault_reversible", "PII Vault Reversible (AES-256-GCM)"


class AIProviderConfig(OrganizationScopedModel):
    """Configuración de proveedor LLM y presupuesto mensual por organización."""

    name = models.CharField(max_length=120)
    provider_type = models.CharField(
        max_length=32,
        choices=AIProviderType.choices,
        default=AIProviderType.LOCAL_DETERMINISTIC,
        db_index=True,
    )
    model_name = models.CharField(max_length=120, default="nexoflow-structured-v1")
    endpoint_url = models.URLField(max_length=500, blank=True, default="")
    encrypted_api_key = models.JSONField(default=dict, blank=True)
    secret_key_version = models.CharField(max_length=32, blank=True, default="")
    is_default = models.BooleanField(default=False, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    pii_protection_mode = models.CharField(
        max_length=24,
        choices=PIIProtectionMode.choices,
        default=PIIProtectionMode.OFF,
    )
    monthly_token_budget = models.PositiveIntegerField(default=500000)
    monthly_cost_limit_usd = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        default=Decimal("25.0000"),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_ai_providers",
    )

    class Meta:
        ordering = ["-is_default", "-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"],
                name="uniq_ai_provider_name_per_org",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "is_active", "is_default"],
                name="idx_aiprov_org_active_def",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.provider_type}:{self.model_name})"


class PromptTemplate(OrganizationScopedModel):
    """Plantilla de prompt versionada e inmutable por clave y organización."""

    key = models.SlugField(max_length=100)
    name = models.CharField(max_length=120)
    task_type = models.CharField(
        max_length=24,
        choices=AITaskType.choices,
        default=AITaskType.EXTRACT,
        db_index=True,
    )
    version = models.PositiveIntegerField(default=1)
    system_prompt = models.TextField()
    user_prompt_template = models.TextField()
    output_schema_name = models.CharField(max_length=64, default="StructuredOutput")
    is_active = models.BooleanField(default=True, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_prompt_templates",
    )

    class Meta:
        ordering = ["key", "-version"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "key", "version"],
                name="uniq_prompt_key_version_per_org",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "key", "is_active"],
                name="idx_prompt_org_key_active",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.key} v{self.version}"


class AIUsageLog(OrganizationScopedModel):
    """Registro de trazabilidad, tokens, costo y bloqueos de seguridad IA."""

    provider_config = models.ForeignKey(
        AIProviderConfig,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="usage_logs",
    )
    prompt_template = models.ForeignKey(
        PromptTemplate,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="usage_logs",
    )
    task_type = models.CharField(
        max_length=24,
        choices=AITaskType.choices,
        db_index=True,
    )
    provider_type = models.CharField(max_length=32)
    model_name = models.CharField(max_length=120)
    prompt_key = models.CharField(max_length=100, blank=True, default="")
    prompt_version = models.PositiveIntegerField(default=1)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    total_tokens = models.PositiveIntegerField(default=0)
    estimated_cost_usd = models.DecimalField(
        max_digits=10,
        decimal_places=6,
        default=Decimal("0.000000"),
    )
    latency_ms = models.PositiveIntegerField(default=0)
    succeeded = models.BooleanField(default=True, db_index=True)
    injection_detected = models.BooleanField(default=False, db_index=True)
    cache_hit = models.BooleanField(default=False, db_index=True)
    fallback_used = models.BooleanField(default=False)
    pii_entities_protected = models.JSONField(default=dict, blank=True)
    estimated_savings_usd = models.DecimalField(
        max_digits=10,
        decimal_places=6,
        default=Decimal("0.000000"),
    )
    error_message = models.CharField(max_length=255, blank=True, default="")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ai_usage_logs",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["organization", "created_at"],
                name="idx_aiusage_org_created",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.task_type} ({self.total_tokens} tok, ok={self.succeeded})"


class AIRoutingPolicy(OrganizationScopedModel):
    """Política de enrutamiento Multi-LLM, Fallback, PII Vault y caché por organización."""

    name = models.CharField(max_length=120)
    primary_provider = models.ForeignKey(
        AIProviderConfig,
        on_delete=models.CASCADE,
        related_name="primary_routing_policies",
    )
    fallback_provider_ids = models.JSONField(default=list, blank=True)
    pii_protection_mode = models.CharField(
        max_length=24,
        choices=PIIProtectionMode.choices,
        default=PIIProtectionMode.VAULT_REVERSIBLE,
    )
    enable_cache = models.BooleanField(default=True)
    cache_ttl_seconds = models.PositiveIntegerField(default=3600)
    is_default = models.BooleanField(default=False, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_ai_routing_policies",
    )

    class Meta:
        ordering = ["-is_default", "-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"],
                name="uniq_ai_routing_policy_name_per_org",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "is_active", "is_default"],
                name="idx_airout_org_active_def",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.pii_protection_mode})"
