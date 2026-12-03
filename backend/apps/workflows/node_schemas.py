"""Esquemas Pydantic y contratos de entrada/salida para los 10 tipos de nodos de NexoFlow."""

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class NodeType(StrEnum):
    """Los 10 tipos iniciales de nodos soportados en el Flow Builder."""

    TRIGGER = "trigger"
    HTTP_REQUEST = "http_request"
    WEBHOOK = "webhook"
    CONDITION = "condition"
    TRANSFORM_DATA = "transform_data"
    AI_PROCESSING = "ai_processing"
    SEND_EMAIL = "send_email"
    APPROVAL = "approval"
    DELAY = "delay"
    END = "end"


class StrictNodeConfig(BaseModel):
    """Base estricta que rechaza campos desconocidos en la configuración de nodos."""

    model_config = ConfigDict(extra="forbid")


class TriggerConfig(StrictNodeConfig):
    """Configuración del nodo Trigger."""

    trigger_mode: Literal["manual", "webhook", "schedule"] = "manual"
    description: str = ""


class HttpRequestConfig(StrictNodeConfig):
    """Configuración del nodo HTTP Request (sujeto a validación SSRF en ejecución)."""

    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"] = "GET"
    url: str = Field(default="https://api.example.com/resource", min_length=1)
    timeout_seconds: int = Field(default=15, ge=1, le=120)
    integration_id: str | None = None
    headers: dict[str, str] = Field(default_factory=dict)
    body: dict[str, Any] | None = None


class WebhookConfig(StrictNodeConfig):
    """Configuración del nodo Webhook saliente."""

    target_url: str = Field(default="https://hooks.example.com/event", min_length=1)
    include_signature: bool = True
    integration_id: str | None = None


class ConditionConfig(StrictNodeConfig):
    """Configuración declarativa del nodo Condition (prohibido eval/exec)."""

    left_path: str = Field(default="input.status", min_length=1)
    operator: Literal["eq", "neq", "gt", "gte", "lt", "lte", "contains", "exists"] = "eq"
    right_value: Any = "approved"


class TransformMapping(StrictNodeConfig):
    """Regla declarativa individual de transformación de campo."""

    source_path: str = Field(min_length=1)
    target_key: str = Field(min_length=1)
    operation: Literal["identity", "trim", "lower", "upper", "to_number", "to_string"] = "identity"


class TransformDataConfig(StrictNodeConfig):
    """Configuración declarativa del nodo Transform Data (sin código arbitrario)."""

    mappings: list[TransformMapping] = Field(default_factory=list)
    pipeline_id: str | None = None


class AiProcessingConfig(StrictNodeConfig):
    """Configuración del nodo AI Processing desacoplado de proveedor."""

    task: Literal["classify", "extract", "summarize", "transform"] = "extract"
    prompt_template_key: str = Field(default="default_extract", min_length=1)
    output_schema_name: str = Field(default="StructuredOutput", min_length=1)
    provider_id: str | None = None
    input_path: str = "trigger.text"


class SendEmailConfig(StrictNodeConfig):
    """Configuración del nodo Send Email."""

    to_template: str = Field(default="{{trigger.requester_email}}", min_length=1)
    subject_template: str = Field(default="Notificación NexoFlow", min_length=1)
    body_template: str = Field(default="Proceso completado.", min_length=1)
    integration_id: str | None = None


class ApprovalConfig(StrictNodeConfig):
    """Configuración del nodo de aprobación humana (transiciona a Waiting Approval)."""

    approver_role: Literal["owner", "admin", "operator"] = "operator"
    instructions: str = Field(default="Revisar y aprobar la continuidad del flujo.", min_length=1)
    timeout_hours: int = Field(default=48, ge=1, le=720)
    required_approvals: int = Field(default=1, ge=1, le=10)
    escalation_role: Literal["owner", "admin"] | None = None
    escalate_after_hours: int | None = Field(default=None, ge=1, le=720)


class DelayConfig(StrictNodeConfig):
    """Configuración del nodo Delay."""

    seconds: int = Field(default=60, ge=1, le=604800)


class EndConfig(StrictNodeConfig):
    """Configuración del nodo End."""

    final_status: Literal["completed", "cancelled"] = "completed"


NODE_CONFIG_MODELS: dict[NodeType, type[StrictNodeConfig]] = {
    NodeType.TRIGGER: TriggerConfig,
    NodeType.HTTP_REQUEST: HttpRequestConfig,
    NodeType.WEBHOOK: WebhookConfig,
    NodeType.CONDITION: ConditionConfig,
    NodeType.TRANSFORM_DATA: TransformDataConfig,
    NodeType.AI_PROCESSING: AiProcessingConfig,
    NodeType.SEND_EMAIL: SendEmailConfig,
    NodeType.APPROVAL: ApprovalConfig,
    NodeType.DELAY: DelayConfig,
    NodeType.END: EndConfig,
}

NODE_TYPE_CATALOG: list[dict[str, Any]] = [
    {
        "type": NodeType.TRIGGER.value,
        "label": "Trigger",
        "category": "Inicio",
        "description": "Punto de entrada que inicia la ejecución del workflow.",
        "input_contract": {"type": "none", "fields": []},
        "output_contract": {"type": "object", "fields": ["payload", "triggered_at", "actor_id"]},
        "default_config": TriggerConfig().model_dump(),
    },
    {
        "type": NodeType.HTTP_REQUEST.value,
        "label": "HTTP Request",
        "category": "Integración",
        "description": "Invoca una API REST externa con protección SSRF y timeout.",
        "input_contract": {"type": "object", "fields": ["headers", "body"]},
        "output_contract": {"type": "object", "fields": ["status_code", "body"]},
        "default_config": HttpRequestConfig().model_dump(),
    },
    {
        "type": NodeType.WEBHOOK.value,
        "label": "Webhook",
        "category": "Integración",
        "description": "Envía eventos firmados con HMAC hacia sistemas externos.",
        "input_contract": {"type": "object", "fields": ["event_payload"]},
        "output_contract": {"type": "object", "fields": ["delivered", "status_code"]},
        "default_config": WebhookConfig().model_dump(),
    },
    {
        "type": NodeType.CONDITION.value,
        "label": "Condition",
        "category": "Control",
        "description": "Evalúa reglas declarativas seguras para bifurcar el flujo.",
        "input_contract": {"type": "object", "fields": ["context"]},
        "output_contract": {"type": "boolean", "fields": ["matched", "branch"]},
        "default_config": ConditionConfig().model_dump(),
    },
    {
        "type": NodeType.TRANSFORM_DATA.value,
        "label": "Transform Data",
        "category": "Datos",
        "description": "Normaliza y mapea campos mediante operaciones declarativas.",
        "input_contract": {"type": "object", "fields": ["source"]},
        "output_contract": {"type": "object", "fields": ["transformed"]},
        "default_config": TransformDataConfig().model_dump(),
    },
    {
        "type": NodeType.AI_PROCESSING.value,
        "label": "AI Processing",
        "category": "Inteligencia",
        "description": "Ejecuta clasificación, extracción o resumen validado por esquema.",
        "input_contract": {"type": "object", "fields": ["text", "variables"]},
        "output_contract": {"type": "object", "fields": ["structured_result", "usage"]},
        "default_config": AiProcessingConfig().model_dump(),
    },
    {
        "type": NodeType.SEND_EMAIL.value,
        "label": "Send Email",
        "category": "Comunicación",
        "description": "Envía notificaciones por correo usando plantillas seguras.",
        "input_contract": {"type": "object", "fields": ["recipient", "variables"]},
        "output_contract": {"type": "object", "fields": ["sent", "message_id"]},
        "default_config": SendEmailConfig().model_dump(),
    },
    {
        "type": NodeType.APPROVAL.value,
        "label": "Approval",
        "category": "Gobernanza",
        "description": "Pausa el proceso en Waiting Approval hasta decisión humana.",
        "input_contract": {"type": "object", "fields": ["summary", "context"]},
        "output_contract": {"type": "object", "fields": ["decision", "decided_by"]},
        "default_config": ApprovalConfig().model_dump(),
    },
    {
        "type": NodeType.DELAY.value,
        "label": "Delay",
        "category": "Control",
        "description": "Programa una espera controlada antes de continuar el grafo.",
        "input_contract": {"type": "object", "fields": ["context"]},
        "output_contract": {"type": "object", "fields": ["resumed_at"]},
        "default_config": DelayConfig().model_dump(),
    },
    {
        "type": NodeType.END.value,
        "label": "End",
        "category": "Fin",
        "description": "Finaliza la rama de ejecución con estado controlado.",
        "input_contract": {"type": "object", "fields": ["result"]},
        "output_contract": {"type": "none", "fields": []},
        "default_config": EndConfig().model_dump(),
    },
]
