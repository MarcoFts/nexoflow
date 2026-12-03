"""Conectores seguros consumidos por el Execution Engine para nodos externos."""

import json
import re
import uuid
from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import EmailMessage
from django.core.validators import validate_email

from apps.integrations.hmac_auth import HEADER_DELIVERY, sign_webhook_payload
from apps.integrations.models import (
    Integration,
    IntegrationStatus,
    WebhookDeliveryLog,
    WebhookDirection,
)
from apps.integrations.services import decrypt_integration_secrets
from apps.integrations.ssrf import safe_https_request

_TEMPLATE_VAR_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_.-]+)\s*\}\}")


def _resolve_path(context: dict[str, Any], path: str) -> Any:
    """Resuelve una ruta punteada segura sobre el contexto del workflow."""
    if not path:
        return None
    current: Any = context
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


def render_safe_template(template: str, context: dict[str, Any]) -> str:
    """Interpola placeholders {{ruta.punteada}} sin usar eval ni str.format."""

    def _replace(match: re.Match[str]) -> str:
        val = _resolve_path(context, match.group(1))
        return "" if val is None else str(val)

    return _TEMPLATE_VAR_RE.sub(_replace, str(template))


def _load_active_integration(
    organization_id: str, integration_id: str | None
) -> Integration | None:
    """Obtiene una integración activa perteneciente a la organización."""
    if not integration_id:
        return None
    integration = (
        Integration.objects.for_organization(organization_id)
        .filter(id=integration_id, status=IntegrationStatus.ACTIVE)
        .first()
    )
    if integration is None:
        raise RuntimeError("La integración configurada no existe o está inactiva.")
    return integration


def execute_http_request_node(
    *,
    organization_id: str,
    config: dict[str, Any],
    context: dict[str, Any],
) -> dict[str, Any]:
    """Ejecuta un nodo HTTP Request con validación SSRF e inyección de secretos."""
    method = str(config.get("method", "GET")).upper()
    raw_url = render_safe_template(str(config.get("url", "")), context).strip()
    timeout_seconds = int(config.get("timeout_seconds", 15))

    headers: dict[str, str] = {
        str(k): render_safe_template(str(v), context)
        for k, v in (config.get("headers") or {}).items()
    }

    integration = _load_active_integration(organization_id, config.get("integration_id"))
    if integration is not None:
        secrets_map = decrypt_integration_secrets(integration)
        if secrets_map.get("bearer_token") and "Authorization" not in headers:
            headers["Authorization"] = f"Bearer {secrets_map['bearer_token']}"
        elif secrets_map.get("api_key") and "X-API-Key" not in headers:
            headers["X-API-Key"] = secrets_map["api_key"]

    raw_body: bytes | None = None
    if method in {"POST", "PUT", "PATCH"} and config.get("body") is not None:
        raw_body = json.dumps(config["body"]).encode("utf-8")
        headers.setdefault("Content-Type", "application/json")

    response = safe_https_request(
        method=method,
        url=raw_url,
        headers=headers,
        body=raw_body,
        timeout_seconds=timeout_seconds,
        organization_id=str(organization_id),
    )
    if response.status_code >= 400:
        raise RuntimeError(f"HTTP Request falló con código {response.status_code}.")

    return {
        "status_code": response.status_code,
        "body": response.json_body if response.json_body is not None else response.body_text,
        "final_url": response.final_url,
    }


def execute_webhook_node(
    *,
    organization_id: str,
    config: dict[str, Any],
    context: dict[str, Any],
) -> dict[str, Any]:
    """Ejecuta un nodo Webhook saliente con firma HMAC-SHA256 y protección SSRF."""
    target_url = render_safe_template(str(config.get("target_url", "")), context).strip()
    include_signature = bool(config.get("include_signature", True))
    raw_body = json.dumps(
        {
            "event": "workflow.webhook",
            "trigger": context.get("trigger", {}),
            "nodes": context.get("nodes", {}),
        }
    ).encode("utf-8")

    headers = {"Content-Type": "application/json"}
    delivery_id = str(uuid.uuid4())
    integration = _load_active_integration(organization_id, config.get("integration_id"))

    if include_signature:
        signing_secret = (
            decrypt_integration_secrets(integration).get("signing_secret")
            if integration is not None
            else None
        ) or f"nexoflow-org-{organization_id}"
        sig_headers = sign_webhook_payload(
            secret=signing_secret,
            raw_body=raw_body,
            delivery_id=delivery_id,
        )
        headers.update(sig_headers)
        delivery_id = sig_headers[HEADER_DELIVERY]

    response = safe_https_request(
        method="POST",
        url=target_url,
        headers=headers,
        body=raw_body,
        timeout_seconds=15,
        organization_id=str(organization_id),
    )
    succeeded = 200 <= response.status_code < 400

    WebhookDeliveryLog.objects.create(
        organization_id=organization_id,
        direction=WebhookDirection.OUTBOUND,
        integration=integration,
        delivery_id=delivery_id,
        target_url=target_url[:500],
        status_code=response.status_code,
        succeeded=succeeded,
        error_message="" if succeeded else f"HTTP {response.status_code}",
    )

    if not succeeded:
        raise RuntimeError(f"Webhook saliente falló con código {response.status_code}.")

    return {
        "delivered": True,
        "status_code": response.status_code,
        "delivery_id": delivery_id,
    }


def execute_send_email_node(
    *,
    organization_id: str,
    config: dict[str, Any],
    context: dict[str, Any],
) -> dict[str, Any]:
    """Ejecuta un nodo Send Email validando dirección destino y usando EmailMessage."""
    recipient = render_safe_template(str(config.get("to_template", "")), context).strip()
    try:
        validate_email(recipient)
    except DjangoValidationError as exc:
        raise RuntimeError(f"Destinatario de correo inválido: '{recipient}'") from exc

    subject = (
        render_safe_template(str(config.get("subject_template", "")), context).strip()
        or "Notificación NexoFlow"
    )
    body = render_safe_template(str(config.get("body_template", "")), context).strip()

    from_email = settings.DEFAULT_FROM_EMAIL
    integration = _load_active_integration(organization_id, config.get("integration_id"))
    if integration is not None and integration.config_json.get("from_email"):
        from_email = str(integration.config_json["from_email"]).strip()

    EmailMessage(
        subject=subject,
        body=body,
        from_email=from_email,
        to=[recipient],
    ).send(fail_silently=False)

    return {
        "sent": True,
        "to": recipient,
        "subject": subject,
        "message_id": str(uuid.uuid4()),
    }
