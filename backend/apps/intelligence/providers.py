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
_THRESHOLD_RE = re.compile(
    r"(?:mayor\s+(?:a|que)|supera(?:r)?|>=|>)\s*\$?\s*(\d+(?:[.,]\d+)?)",
    re.IGNORECASE,
)
_QUORUM_RE = re.compile(
    r"(?:qu[oó]rum\s*(?:de)?\s*(\d+)|(\d+)\s*aprobacion(?:es)?)",
    re.IGNORECASE,
)
_HTTP_STATUS_RE = re.compile(r"\b(400|401|403|404|408|422|429|500|502|503|504)\b")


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


def _generate_deterministic_workflow(plain_text: str) -> dict[str, Any]:
    """Construye un grafo DAG válido de NexoFlow a partir de una descripción en lenguaje natural."""
    lowered = plain_text.lower()

    trigger_mode = "manual"
    if "webhook" in lowered:
        trigger_mode = "webhook"
    elif any(k in lowered for k in ("cron", "diario", "diaria", "programad", "schedule", "cada ")):
        trigger_mode = "schedule"

    nodes: list[dict[str, Any]] = [
        {
            "id": "trigger_1",
            "type": "trigger",
            "label": "Disparador inicial",
            "position": {"x": 80, "y": 180},
            "config": {
                "trigger_mode": trigger_mode,
                "description": plain_text[:180],
            },
        }
    ]
    variables: list[dict[str, Any]] = [
        {"name": "source", "type": "string", "default_value": trigger_mode},
    ]

    x_cursor = 340
    pre_branch_nodes: list[dict[str, Any]] = []

    if any(
        k in lowered
        for k in ("ia", "ai", "clasifica", "extrae", "resume", "factura", "documento", "texto")
    ):
        ai_task = "extract"
        schema_name = "ExtractionOutput"
        ai_label = "Extracción IA"
        if any(k in lowered for k in ("clasifica", "categor", "classify")):
            ai_task = "classify"
            schema_name = "ClassificationOutput"
            ai_label = "Clasificación IA"
        elif any(k in lowered for k in ("resume", "resumen", "summar")):
            ai_task = "summarize"
            schema_name = "SummaryOutput"
            ai_label = "Resumen IA"

        pre_branch_nodes.append(
            {
                "id": "ai_1",
                "type": "ai_processing",
                "label": ai_label,
                "position": {"x": x_cursor, "y": 180},
                "config": {
                    "task": ai_task,
                    "prompt_template_key": f"copilot_{ai_task}",
                    "output_schema_name": schema_name,
                    "input_path": "trigger.text",
                },
            }
        )
        x_cursor += 260

    if any(k in lowered for k in ("normaliza", "transforma", "mapea", "formato", "limpia")):
        pre_branch_nodes.append(
            {
                "id": "transform_1",
                "type": "transform_data",
                "label": "Normalizar datos",
                "position": {"x": x_cursor, "y": 180},
                "config": {
                    "mappings": [
                        {
                            "source_path": "trigger.email",
                            "target_key": "normalized_email",
                            "operation": "lower",
                        },
                        {
                            "source_path": "trigger.amount",
                            "target_key": "amount_number",
                            "operation": "to_number",
                        },
                    ],
                },
            }
        )
        x_cursor += 260

    nodes.extend(pre_branch_nodes)

    threshold_match = _THRESHOLD_RE.search(plain_text)
    has_condition = threshold_match is not None or any(
        k in lowered for k in ("si ", "cuando ", "condici", "urgente", "monto", "umbral")
    )
    has_approval = any(
        k in lowered
        for k in ("aprobac", "aprobar", "quórum", "quorum", "finanzas", "gerencia", "revisar")
    )
    has_http = any(k in lowered for k in ("api", "crm", "erp", "http", "consultar", "registrar"))
    has_webhook_out = any(
        k in lowered for k in ("callback", "webhook saliente", "notificar webhook")
    )
    has_delay = any(k in lowered for k in ("espera", "delay", "minuto", "hora"))
    has_email = any(
        k in lowered for k in ("correo", "email", "mail", "notificar", "avisar", "enviar")
    )

    edges: list[dict[str, Any]] = []
    prev_id = "trigger_1"
    for node in pre_branch_nodes:
        edges.append({"id": f"e_{prev_id}_{node['id']}", "source": prev_id, "target": node["id"]})
        prev_id = node["id"]

    threshold_val: float | str = 5000
    if threshold_match is not None:
        raw_num = threshold_match.group(1).replace(",", ".")
        threshold_val = float(raw_num) if "." in raw_num else int(raw_num)

    quorum_val = 1
    quorum_match = _QUORUM_RE.search(plain_text)
    if quorum_match is not None:
        raw_q = quorum_match.group(1) or quorum_match.group(2)
        if raw_q:
            quorum_val = max(1, min(10, int(raw_q)))

    approver_role = (
        "owner" if any(k in lowered for k in ("owner", "propietario", "geren")) else "admin"
    )

    true_branch_ids: list[str] = []
    if has_condition:
        cond_node = {
            "id": "condition_1",
            "type": "condition",
            "label": f"Evaluar monto > {threshold_val}" if threshold_match else "Evaluar condición",
            "position": {"x": x_cursor, "y": 180},
            "config": {
                "left_path": "trigger.amount"
                if (threshold_match or "monto" in lowered)
                else "trigger.priority",
                "operator": "gt" if (threshold_match or "monto" in lowered) else "eq",
                "right_value": threshold_val
                if (threshold_match or "monto" in lowered)
                else "urgent",
            },
        }
        nodes.append(cond_node)
        edges.append({"id": f"e_{prev_id}_condition_1", "source": prev_id, "target": "condition_1"})
        variables.append(
            {"name": "approval_threshold", "type": "number", "default_value": threshold_val}
        )
        x_cursor += 260

        branch_x = x_cursor
        if has_approval:
            nodes.append(
                {
                    "id": "approval_1",
                    "type": "approval",
                    "label": f"Aprobación ({quorum_val} firma/s)"
                    if quorum_val > 1
                    else "Aprobación requerida",
                    "position": {"x": branch_x, "y": 90},
                    "config": {
                        "approver_role": approver_role,
                        "instructions": "Revisar operación que supera el umbral definido.",
                        "timeout_hours": 24,
                        "required_approvals": quorum_val,
                        "escalation_role": "owner" if "escala" in lowered else None,
                        "escalate_after_hours": 12 if "escala" in lowered else None,
                    },
                }
            )
            true_branch_ids.append("approval_1")
            branch_x += 260

        if has_http:
            nodes.append(
                {
                    "id": "http_1",
                    "type": "http_request",
                    "label": "Sincronizar API externa",
                    "position": {"x": branch_x, "y": 90},
                    "config": {
                        "method": "POST",
                        "url": "https://api.example.com/v1/records",
                        "timeout_seconds": 15,
                        "headers": {"Content-Type": "application/json"},
                        "body": {"source": "nexoflow"},
                    },
                }
            )
            true_branch_ids.append("http_1")
            branch_x += 260

        if has_email or not true_branch_ids:
            nodes.append(
                {
                    "id": "email_1",
                    "type": "send_email",
                    "label": "Notificar por correo",
                    "position": {"x": branch_x, "y": 90},
                    "config": {
                        "to_template": "{{trigger.email}}",
                        "subject_template": "NexoFlow: Operación procesada",
                        "body_template": "Se completó el flujo para {{trigger.email}}.",
                    },
                }
            )
            true_branch_ids.append("email_1")
            branch_x += 260

        nodes.append(
            {
                "id": "email_standard",
                "type": "send_email",
                "label": "Registro estándar",
                "position": {"x": x_cursor, "y": 290},
                "config": {
                    "to_template": "{{trigger.email}}",
                    "subject_template": "NexoFlow: Procesamiento automático",
                    "body_template": "Operación aprobada automáticamente sin escalamiento.",
                },
            }
        )

        edges.append(
            {
                "id": f"e_cond_true_{true_branch_ids[0]}",
                "source": "condition_1",
                "target": true_branch_ids[0],
                "label": "true",
            }
        )
        for idx in range(len(true_branch_ids) - 1):
            edges.append(
                {
                    "id": f"e_{true_branch_ids[idx]}_{true_branch_ids[idx + 1]}",
                    "source": true_branch_ids[idx],
                    "target": true_branch_ids[idx + 1],
                }
            )
        edges.append(
            {
                "id": "e_cond_false_standard",
                "source": "condition_1",
                "target": "email_standard",
                "label": "false",
            }
        )

        end_x = max(branch_x, x_cursor + 260)
        nodes.append(
            {
                "id": "end_1",
                "type": "end",
                "label": "Fin del flujo",
                "position": {"x": end_x, "y": 180},
                "config": {"final_status": "completed"},
            }
        )
        edges.append(
            {
                "id": f"e_{true_branch_ids[-1]}_end_1",
                "source": true_branch_ids[-1],
                "target": "end_1",
            }
        )
        edges.append(
            {
                "id": "e_email_standard_end_1",
                "source": "email_standard",
                "target": "end_1",
            }
        )
    else:
        linear_nodes: list[dict[str, Any]] = []
        if has_approval:
            linear_nodes.append(
                {
                    "id": "approval_1",
                    "type": "approval",
                    "label": f"Aprobación ({quorum_val} firma/s)"
                    if quorum_val > 1
                    else "Aprobación humana",
                    "position": {"x": x_cursor, "y": 180},
                    "config": {
                        "approver_role": approver_role,
                        "instructions": "Revisar solicitud antes de continuar.",
                        "timeout_hours": 24,
                        "required_approvals": quorum_val,
                    },
                }
            )
            x_cursor += 260
        if has_http:
            linear_nodes.append(
                {
                    "id": "http_1",
                    "type": "http_request",
                    "label": "Llamar API externa",
                    "position": {"x": x_cursor, "y": 180},
                    "config": {
                        "method": "POST",
                        "url": "https://api.example.com/v1/records",
                        "timeout_seconds": 15,
                    },
                }
            )
            x_cursor += 260
        if has_webhook_out:
            linear_nodes.append(
                {
                    "id": "webhook_1",
                    "type": "webhook",
                    "label": "Enviar Webhook firmado",
                    "position": {"x": x_cursor, "y": 180},
                    "config": {
                        "target_url": "https://hooks.example.com/nexoflow",
                        "include_signature": True,
                    },
                }
            )
            x_cursor += 260
        if has_delay:
            linear_nodes.append(
                {
                    "id": "delay_1",
                    "type": "delay",
                    "label": "Espera controlada",
                    "position": {"x": x_cursor, "y": 180},
                    "config": {"seconds": 60},
                }
            )
            x_cursor += 260
        if has_email or not (pre_branch_nodes or linear_nodes):
            linear_nodes.append(
                {
                    "id": "email_1",
                    "type": "send_email",
                    "label": "Enviar notificación",
                    "position": {"x": x_cursor, "y": 180},
                    "config": {
                        "to_template": "{{trigger.email}}",
                        "subject_template": "NexoFlow: Notificación de flujo",
                        "body_template": "Ejecución completada correctamente.",
                    },
                }
            )
            x_cursor += 260

        nodes.extend(linear_nodes)
        for node in linear_nodes:
            edges.append(
                {"id": f"e_{prev_id}_{node['id']}", "source": prev_id, "target": node["id"]}
            )
            prev_id = node["id"]

        nodes.append(
            {
                "id": "end_1",
                "type": "end",
                "label": "Fin del flujo",
                "position": {"x": x_cursor, "y": 180},
                "config": {"final_status": "completed"},
            }
        )
        edges.append({"id": f"e_{prev_id}_end_1", "source": prev_id, "target": "end_1"})

    short_name = " ".join(plain_text.strip().split()[:6]).rstrip(".,;:")
    flow_name = f"Copilot: {short_name}"[:120] if short_name else "Flujo generado por AI Copilot"
    suggested_tests = [
        {
            "name": "Camino feliz estándar",
            "description": "Verifica que el flujo complete la ejecución sandbox sin errores.",
            "input_payload": {
                "email": "ops@example.com",
                "amount": 1000,
                "priority": "normal",
                "text": "Factura FAC-1001 por USD 1000 para ops@example.com",
            },
            "mock_responses": {},
            "assertions": [
                {"path": "status", "operator": "eq", "expected": "completed"},
            ],
        }
    ]
    if has_condition:
        high_amount = int(threshold_val) + 500 if isinstance(threshold_val, (int, float)) else 10000
        suggested_tests.append(
            {
                "name": "Ruta umbral crítico",
                "description": "Valida el comportamiento cuando se supera el umbral configurado.",
                "input_payload": {
                    "email": "finance@example.com",
                    "amount": high_amount,
                    "priority": "urgent",
                    "text": f"Operación crítica por USD {high_amount}",
                },
                "mock_responses": {},
                "assertions": [
                    {"path": "status", "operator": "eq", "expected": "completed"},
                ],
            }
        )

    return {
        "name": flow_name,
        "description": plain_text[:300],
        "rationale": (
            f"Se diseñó un DAG con {len(nodes)} nodos y {len(edges)} conexiones usando disparador "
            f"'{trigger_mode}', validado contra los esquemas oficiales de NexoFlow."
        ),
        "definition": {
            "variables": variables,
            "nodes": nodes,
            "edges": edges,
        },
        "suggested_test_cases": suggested_tests,
    }


def _diagnose_deterministic_failure(plain_text: str) -> dict[str, Any]:
    """Analiza un contexto de error serializado (ya protegido con PII Vault) y propone fix."""
    parsed: dict[str, Any] = {}
    try:
        loaded = json.loads(plain_text)
        if isinstance(loaded, dict):
            parsed = loaded
    except json.JSONDecodeError:
        parsed = {}

    error_code = str(parsed.get("error_code") or "")
    error_message = str(parsed.get("error_message") or parsed.get("node_error") or plain_text[:500])
    error_text = f"{error_code} {error_message}".strip()
    lowered = error_text.lower()
    failed_node_id = parsed.get("failed_node_id") or None
    if isinstance(failed_node_id, str) and not failed_node_id.strip():
        failed_node_id = None

    if any(
        k in lowered
        for k in ("ssrf", "egress", "allowlist", "privad", "https://", "127.0.0.1", "localhost")
    ):
        return {
            "root_cause": "Bloqueo de seguridad SSRF o Egress Firewall en nodo saliente",
            "category": "ssrf_egress",
            "severity": "high",
            "explanation": (
                "La URL de destino fue rechazada por usar HTTP inseguro, apuntar a una IP privada "
                "o no estar autorizada en la política Egress Allowlist de la organización."
            ),
            "recommended_actions": [
                "Verifica que la URL del nodo HTTP/Webhook utilice HTTPS público válido.",
                (
                    "Si la organización tiene Egress Firewall activo, "
                    "agrega el dominio en Settings -> Seguridad."
                ),
                "Prueba la corrección usando Time-Travel Replay desde el nodo afectado.",
            ],
            "suggested_override_context": {"target_host_verified": True},
            "suggested_replay_node_id": failed_node_id,
            "confidence": 0.91,
        }

    status_match = _HTTP_STATUS_RE.search(error_text)
    if status_match or any(
        k in lowered for k in ("http", "status", "bad gateway", "502", "503", "401", "403", "404")
    ):
        code = status_match.group(1) if status_match else "5xx"
        return {
            "root_cause": f"Error HTTP {code} al comunicarse con servicio externo",
            "category": "http_upstream",
            "severity": "high",
            "explanation": (
                f"El servicio remoto respondió con código {code}. Puede deberse a credenciales "
                "vencidas, endpoint incorrecto o indisponibilidad temporal del proveedor."
            ),
            "recommended_actions": [
                "Revisa las credenciales o headers de autorización del conector en el nodo.",
                "Valida el payload enviado en el último nodo antes del fallo.",
                "Ejecuta Time-Travel Replay con contexto corregido una vez disponible el servicio.",
            ],
            "suggested_override_context": {"retry_reason": "upstream_recovered"},
            "suggested_replay_node_id": failed_node_id,
            "confidence": 0.87,
        }

    if any(k in lowered for k in ("injection", "cuota", "quota", "pydantic", "salida ia", "429")):
        return {
            "root_cause": "Bloqueo de guardrail IA o límite de cuota/esquema",
            "category": "ai_guardrail",
            "severity": "medium",
            "explanation": (
                "La capa de IA detuvo la ejecución por detección de prompt injection, "
                "exceso de cuota mensual o respuesta que no cumplió el esquema Pydantic estricto."
            ),
            "recommended_actions": [
                "Sanea el texto de entrada eliminando instrucciones sospechosas.",
                "Revisa el presupuesto mensual en AI Intelligence Studio.",
                "Usa Time-Travel Replay inyectando un texto limpio en el nodo de entrada.",
            ],
            "suggested_override_context": {"text": "Contenido saneado para reintento seguro"},
            "suggested_replay_node_id": failed_node_id,
            "confidence": 0.88,
        }

    if any(k in lowered for k in ("timeout", "timed out", "tiempo agotado")):
        return {
            "root_cause": "Tiempo de espera agotado (Timeout) en ejecución",
            "category": "timeout",
            "severity": "medium",
            "explanation": (
                "La operación superó el límite de tiempo configurado "
                "sin recibir respuesta del destino."
            ),
            "recommended_actions": [
                (
                    "Aumenta `timeout_seconds` en la configuración del nodo HTTP "
                    "si el proveedor es lento."
                ),
                "Re-ejecuta desde el nodo fallido mediante Time-Travel Replay.",
            ],
            "suggested_override_context": {"retry_timeout_adjusted": True},
            "suggested_replay_node_id": failed_node_id,
            "confidence": 0.85,
        }

    if any(k in lowered for k in ("aprobac", "rechazad", "rejected")):
        return {
            "root_cause": "Flujo detenido por rechazo en nodo de aprobación",
            "category": "approval_rejected",
            "severity": "low",
            "explanation": (
                "Un revisor rechazó la solicitud de aprobación o venció el tiempo de espera."
            ),
            "recommended_actions": [
                "Verifica los comentarios del revisor en Approval Center.",
                "Si los datos fueron corregidos, lanza un Replay ajustando el monto o contexto.",
            ],
            "suggested_override_context": {"amount": 1000},
            "suggested_replay_node_id": failed_node_id,
            "confidence": 0.84,
        }

    return {
        "root_cause": "Error de validación o datos incompletos en el contexto de ejecución",
        "category": "validation_data",
        "severity": "medium",
        "explanation": (
            f"El nodo falló al procesar los datos de entrada ({error_text[:180]}). "
            "Inyectar los campos faltantes vía Time-Travel Replay permite "
            "reanudar sin reiniciar todo el flujo."
        ),
        "recommended_actions": [
            "Carga el JSON sugerido en Time-Travel Replay para completar los campos esperados.",
            "Agrega un nodo Transform Data previo para normalizar entradas opcionales.",
        ],
        "suggested_override_context": {
            "email": "ops@example.com",
            "amount": 1000,
            "text": "Payload corregido desde AI Debugger",
        },
        "suggested_replay_node_id": failed_node_id,
        "confidence": 0.82,
    }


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
        elif schema == "WorkflowCopilotOutput":
            payload = _generate_deterministic_workflow(plain_text)
        elif schema == "ExecutionDiagnosisOutput":
            payload = _diagnose_deterministic_failure(plain_text)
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
