"""Capa agnóstica de proveedores de IA (BaseAIProvider) e implementaciones."""

import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from apps.core.crypto import EncryptedPayload, EnvKeyProvider, TenantSecretCipher
from apps.integrations.ssrf import safe_https_request
from apps.intelligence.models import AIProviderConfig, AIProviderType

_EMAIL_RE = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
_AMOUNT_RE = re.compile(r"(?:\$|USD\s*)\d+(?:[.,]\d{1,2})?", re.IGNORECASE)
_DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_ORDER_RE = re.compile(r"\b[A-Z]{2,5}-\d{2,8}\b")


@dataclass(frozen=True)
class AIRequest:
    """Solicitud normalizada hacia cualquier proveedor de IA."""

    task_type: str
    system_prompt: str
    user_prompt: str
    untrusted_text: str
    output_schema_name: str
    model_name: str
    max_tokens: int = 1024


@dataclass(frozen=True)
class AIResponse:
    """Respuesta cruda y telemetría de consumo devuelta por el proveedor."""

    raw_output: Any
    input_tokens: int
    output_tokens: int
    model_name: str
    provider_type: str


class BaseAIProvider(ABC):
    """Interfaz abstracta obligatoria para todos los proveedores LLM de NexoFlow."""

    provider_type: str = AIProviderType.LOCAL_DETERMINISTIC

    def __init__(self, *, model_name: str = "nexoflow-structured-v1") -> None:
        self.model_name = model_name

    @abstractmethod
    def invoke(self, request: AIRequest) -> AIResponse:
        """Ejecuta la inferencia y retorna respuesta cruda más tokens consumidos."""

    def estimate_cost_usd(self, input_tokens: int, output_tokens: int) -> Decimal:
        """Calcula el costo estimado en USD con aritmética decimal exacta."""
        in_cost = (Decimal(input_tokens) / Decimal(1000)) * Decimal("0.00015")
        out_cost = (Decimal(output_tokens) / Decimal(1000)) * Decimal("0.00060")
        return (in_cost + out_cost).quantize(Decimal("0.000001"))


def _strip_untrusted_tags(framed_text: str) -> str:
    """Extrae el texto plano contenido dentro de <untrusted_data> para análisis local."""
    text = framed_text.removeprefix("<untrusted_data>\n")
    text = text.removesuffix("\n</untrusted_data>")
    return text.strip()


class LocalDeterministicAIProvider(BaseAIProvider):
    """Proveedor determinista offline para desarrollo, pruebas y respaldo seguro."""

    provider_type = AIProviderType.LOCAL_DETERMINISTIC

    def invoke(self, request: AIRequest) -> AIResponse:
        """Genera una salida estructurada determinista según el esquema solicitado."""
        plain_text = _strip_untrusted_tags(request.untrusted_text)
        lowered = plain_text.lower()
        input_tokens = max(1, (len(request.system_prompt) + len(request.user_prompt)) // 4)
        schema = request.output_schema_name

        if schema == "ClassificationOutput" or (
            schema == "StructuredOutput" and request.task_type == "classify"
        ):
            if any(w in lowered for w in ("billing", "factura", "pago", "invoice")):
                category = "billing"
                tags = ["finance", "billing"]
            elif any(w in lowered for w in ("error", "fallo", "incidente", "outage")):
                category = "incident"
                tags = ["support", "urgent"]
            elif any(w in lowered for w in ("contrato", "legal", "nda", "cláusula")):
                category = "legal"
                tags = ["compliance", "legal"]
            else:
                category = "general"
                tags = ["general"]

            payload: dict[str, Any] = (
                {
                    "category": category,
                    "confidence": 0.92,
                    "rationale": f"Clasificado como '{category}' por análisis léxico determinista.",
                    "tags": tags,
                }
                if schema == "ClassificationOutput"
                else {
                    "result": {"category": category, "tags": tags},
                    "summary": f"Clasificación: {category}",
                    "confidence": 0.92,
                }
            )
        elif schema == "ExtractionOutput":
            emails = _EMAIL_RE.findall(plain_text)
            amounts = _AMOUNT_RE.findall(plain_text)
            dates = _DATE_RE.findall(plain_text)
            codes = _ORDER_RE.findall(plain_text)
            entities = {
                "emails": emails,
                "amounts": amounts,
                "dates": dates,
                "reference_codes": codes,
                "word_count": len(plain_text.split()),
            }
            missing = [k for k in ("emails", "amounts") if not entities[k]]
            payload = {
                "entities": entities,
                "missing_fields": missing,
                "confidence": 0.90 if not missing else 0.78,
            }
        elif schema == "SummaryOutput":
            sentences = [s.strip() for s in re.split(r"[.!?]+", plain_text) if s.strip()]
            summary = ". ".join(sentences[:2])[:220] or plain_text[:220] or "Sin contenido."
            sentiment = "neutral"
            if any(w in lowered for w in ("excelente", "gracias", "aprobado", "success")):
                sentiment = "positive"
            elif any(w in lowered for w in ("error", "fallo", "urgente", "problema")):
                sentiment = "negative"
            payload = {
                "summary": summary,
                "key_points": sentences[:3] if sentences else [summary],
                "sentiment": sentiment,
            }
        elif schema == "TransformOutput":
            payload = {
                "transformed_data": {
                    "normalized_text": " ".join(plain_text.split()),
                    "word_count": len(plain_text.split()),
                    "char_count": len(plain_text),
                },
                "notes": "Texto normalizado de forma determinista.",
            }
        else:
            emails = _EMAIL_RE.findall(plain_text)
            payload = {
                "result": {
                    "task_type": request.task_type,
                    "extracted_emails": emails,
                    "word_count": len(plain_text.split()),
                    "preview": plain_text[:140],
                },
                "summary": plain_text[:180] or "Procesamiento estructurado completado.",
                "confidence": 0.88,
            }

        serialized = json.dumps(payload, ensure_ascii=False)
        output_tokens = max(1, len(serialized) // 4)
        return AIResponse(
            raw_output=payload,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            model_name=self.model_name,
            provider_type=self.provider_type,
        )


class OpenAICompatibleHTTPSProvider(BaseAIProvider):
    """Adaptador HTTPS seguro (con protección SSRF) para endpoints compatibles con OpenAI."""

    def __init__(
        self,
        *,
        endpoint_url: str,
        api_key: str,
        model_name: str,
        provider_type: str = AIProviderType.OPENAI_COMPATIBLE,
    ) -> None:
        super().__init__(model_name=model_name)
        self.endpoint_url = endpoint_url
        self.api_key = api_key
        self.provider_type = provider_type

    def invoke(self, request: AIRequest) -> AIResponse:
        """Invoca el endpoint externo mediante safe_https_request sin exponer la API key."""
        body = json.dumps(
            {
                "model": self.model_name,
                "max_tokens": request.max_tokens,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": request.system_prompt},
                    {"role": "user", "content": request.user_prompt},
                ],
            }
        ).encode("utf-8")

        response = safe_https_request(
            method="POST",
            url=self.endpoint_url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            body=body,
            timeout_seconds=30,
        )
        if response.status_code >= 400 or not isinstance(response.json_body, dict):
            raise RuntimeError(f"Proveedor IA devolvió error HTTP {response.status_code}.")

        choices = response.json_body.get("choices") or []
        content = choices[0]["message"]["content"] if choices else "{}"
        usage = response.json_body.get("usage") or {}
        return AIResponse(
            raw_output=content,
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            model_name=self.model_name,
            provider_type=self.provider_type,
        )


def resolve_provider(provider_config: AIProviderConfig | None) -> BaseAIProvider:
    """Resuelve e instancia el proveedor agnóstico descifrando su API key en backend."""
    if (
        provider_config is None
        or provider_config.provider_type == AIProviderType.LOCAL_DETERMINISTIC
    ):
        model_name = (
            provider_config.model_name if provider_config is not None else "nexoflow-structured-v1"
        )
        return LocalDeterministicAIProvider(model_name=model_name)

    if not provider_config.endpoint_url:
        raise ValueError("El proveedor externo requiere 'endpoint_url' configurado.")
    if not provider_config.encrypted_api_key:
        raise ValueError("El proveedor externo requiere una API key cifrada.")

    cipher = TenantSecretCipher(EnvKeyProvider.from_env())
    api_key = cipher.decrypt(
        EncryptedPayload.from_dict(provider_config.encrypted_api_key),
        organization_id=str(provider_config.organization_id),
        record_id=str(provider_config.id),
        field_name="api_key",
    )
    return OpenAICompatibleHTTPSProvider(
        endpoint_url=provider_config.endpoint_url,
        api_key=api_key,
        model_name=provider_config.model_name,
        provider_type=provider_config.provider_type,
    )
