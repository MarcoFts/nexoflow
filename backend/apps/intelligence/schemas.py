"""Esquemas Pydantic estrictos para validar salidas de LLM como untrusted data."""

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictAIOutput(BaseModel):
    """Base estricta que prohíbe campos inesperados en respuestas de modelos IA."""

    model_config = ConfigDict(extra="forbid")


class ClassificationOutput(StrictAIOutput):
    """Salida estructurada para clasificación de texto."""

    category: str = Field(min_length=1, max_length=80)
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = Field(min_length=1)
    tags: list[str] = Field(default_factory=list)


class ExtractionOutput(StrictAIOutput):
    """Salida estructurada para extracción de entidades."""

    entities: dict[str, Any] = Field(default_factory=dict)
    missing_fields: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)


class SummaryOutput(StrictAIOutput):
    """Salida estructurada para resumen y análisis de sentimiento."""

    summary: str = Field(min_length=1)
    key_points: list[str] = Field(default_factory=list)
    sentiment: Literal["positive", "neutral", "negative"] = "neutral"


class TransformOutput(StrictAIOutput):
    """Salida estructurada para transformación semántica controlada."""

    transformed_data: dict[str, Any] = Field(default_factory=dict)
    notes: str = ""


class StructuredOutput(StrictAIOutput):
    """Esquema estructurado genérico por defecto."""

    result: dict[str, Any] = Field(default_factory=dict)
    summary: str = ""
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)


OUTPUT_SCHEMA_REGISTRY: dict[str, type[StrictAIOutput]] = {
    "ClassificationOutput": ClassificationOutput,
    "ExtractionOutput": ExtractionOutput,
    "SummaryOutput": SummaryOutput,
    "TransformOutput": TransformOutput,
    "StructuredOutput": StructuredOutput,
}


def validate_ai_output(schema_name: str, raw_output: Any) -> dict[str, Any]:
    """Valida estrictamente la salida del modelo contra el esquema Pydantic registrado."""
    model_cls = OUTPUT_SCHEMA_REGISTRY.get(schema_name)
    if model_cls is None:
        raise ValueError(f"Esquema de salida IA desconocido: {schema_name}")

    parsed: Any = raw_output
    if isinstance(raw_output, str):
        try:
            parsed = json.loads(raw_output)
        except json.JSONDecodeError as exc:
            raise ValueError("La respuesta del modelo no es un JSON válido.") from exc

    if not isinstance(parsed, dict):
        raise ValueError("La salida estructurada del modelo debe ser un objeto JSON.")

    validated = model_cls.model_validate(parsed)
    return validated.model_dump()
