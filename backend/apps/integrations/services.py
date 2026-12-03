"""Servicios de gestión de integraciones, cifrado AES-256-GCM y webhooks HMAC."""

import json
import secrets
from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import EmailMessage
from django.core.validators import validate_email
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import status
from rest_framework.exceptions import APIException, NotFound, ValidationError

from apps.audit.services import record_audit_event
from apps.core.crypto import EncryptedPayload, EnvKeyProvider, TenantSecretCipher
from apps.core.logging import redact_value
from apps.core.tenancy import tenant_transaction
from apps.integrations.hmac_auth import (
    HEADER_DELIVERY,
    HEADER_SIGNATURE,
    HEADER_TIMESTAMP,
    WebhookSignatureError,
    sign_webhook_payload,
    verify_webhook_signature,
)
from apps.integrations.models import (
    Integration,
    IntegrationStatus,
    IntegrationType,
    WebhookDeliveryLog,
    WebhookDirection,
    WebhookEndpoint,
)
from apps.integrations.ssrf import SSRFBlockedError, safe_https_request, validate_url_syntax
from apps.workflows.models import Workflow

MAX_WEBHOOK_BODY_BYTES = 262144  # 256 KiB


class WebhookReplayError(APIException):
    """Error HTTP 409 cuando se reutiliza un delivery_id ya procesado."""

    status_code = status.HTTP_409_CONFLICT
    default_detail = "Webhook duplicado detectado (anti-replay)."
    default_code = "webhook_replay"


class WebhookUnauthorizedError(APIException):
    """Error HTTP 401 cuando la firma HMAC-SHA256 o el timestamp es inválido."""

    status_code = status.HTTP_401_UNAUTHORIZED
    default_detail = "Firma HMAC-SHA256 inválida."
    default_code = "webhook_unauthorized"


def get_secret_cipher() -> TenantSecretCipher:
    """Construye el cifrador multi-tenant usando el proveedor de claves activo."""
    return TenantSecretCipher(EnvKeyProvider.from_env())


def validate_integration_config(integration_type: str, config_json: Any) -> dict[str, Any]:
    """Valida sintácticamente la configuración no secreta de un conector."""
    if config_json is None:
        return {}
    if not isinstance(config_json, dict):
        raise ValidationError({"config_json": "La configuración debe ser un objeto JSON."})

    cleaned = dict(config_json)
    try:
        if integration_type == IntegrationType.REST_API and cleaned.get("base_url"):
            validate_url_syntax(str(cleaned["base_url"]))
        elif integration_type == IntegrationType.WEBHOOK_OUTBOUND and cleaned.get("target_url"):
            validate_url_syntax(str(cleaned["target_url"]))
        elif integration_type == IntegrationType.SMTP_EMAIL and cleaned.get("from_email"):
            validate_email(str(cleaned["from_email"]))
    except (SSRFBlockedError, DjangoValidationError) as exc:
        raise ValidationError({"config_json": str(exc)}) from exc

    return cleaned


def _encrypt_secrets_dict(
    *,
    cipher: TenantSecretCipher,
    organization_id: str,
    record_id: str,
    secrets_map: dict[str, str],
    existing: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], str]:
    """Cifra claves secretas individuales vinculadas al tenant mediante AAD."""
    encrypted = dict(existing or {})
    key_version = cipher._provider.active_key_id
    for raw_key, raw_val in secrets_map.items():
        field_name = str(raw_key).strip()
        if not field_name or raw_val is None:
            continue
        payload = cipher.encrypt(
            str(raw_val),
            organization_id=organization_id,
            record_id=record_id,
            field_name=field_name,
        )
        encrypted[field_name] = payload.to_dict()
    return encrypted, key_version


def decrypt_integration_secrets(integration: Integration) -> dict[str, str]:
    """Descifra los secretos de una integración verificando su AAD multi-tenant."""
    if not integration.encrypted_secrets:
        return {}
    cipher = get_secret_cipher()
    org_id = str(integration.organization_id)
    rec_id = str(integration.id)
    decrypted: dict[str, str] = {}
    for field_name, enc_dict in integration.encrypted_secrets.items():
        payload = EncryptedPayload.from_dict(enc_dict)
        decrypted[field_name] = cipher.decrypt(
            payload,
            organization_id=org_id,
            record_id=rec_id,
            field_name=field_name,
        )
    return decrypted


def _build_unique_slug(organization_id, name: str) -> str:
    """Genera un slug único dentro de la organización."""
    base_slug = slugify(name)[:100] or f"conector-{secrets.token_hex(4)}"
    candidate = base_slug
    if Integration.objects.for_organization(organization_id).filter(slug=candidate).exists():
        candidate = f"{base_slug[:90]}-{secrets.token_hex(4)}"
    return candidate


def create_integration(
    *,
    organization,
    actor,
    name: str,
    integration_type: str,
    description: str = "",
    config_json: dict[str, Any] | None = None,
    secrets_map: dict[str, str] | None = None,
) -> Integration:
    """Crea una integración en la organización cifrando sus secretos con AES-256-GCM."""
    cleaned_config = validate_integration_config(integration_type, config_json or {})
    cipher = get_secret_cipher()

    with tenant_transaction(organization.id):
        slug = _build_unique_slug(organization.id, name)
        integration = Integration.objects.create(
            organization=organization,
            name=name.strip(),
            slug=slug,
            integration_type=integration_type,
            status=IntegrationStatus.ACTIVE,
            description=description.strip(),
            config_json=cleaned_config,
            created_by=actor,
        )
        if secrets_map:
            encrypted, key_version = _encrypt_secrets_dict(
                cipher=cipher,
                organization_id=str(organization.id),
                record_id=str(integration.id),
                secrets_map=secrets_map,
            )
            integration.encrypted_secrets = encrypted
            integration.secret_key_version = key_version
            integration.save(
                update_fields=["encrypted_secrets", "secret_key_version", "updated_at"]
            )

        record_audit_event(
            "integration.created",
            organization=organization,
            actor=actor,
            resource_type="integration",
            resource_id=str(integration.id),
            metadata={
                "integration_type": integration_type,
                "secret_keys": sorted(integration.encrypted_secrets.keys()),
            },
        )
        return integration


def update_integration(
    *,
    organization,
    integration: Integration,
    actor,
    name: str | None = None,
    status_value: str | None = None,
    description: str | None = None,
    config_json: dict[str, Any] | None = None,
    secrets_map: dict[str, str] | None = None,
    remove_secret_keys: list[str] | None = None,
) -> Integration:
    """Actualiza configuración y/o secretos cifrados de una integración."""
    cipher = get_secret_cipher()

    with tenant_transaction(organization.id):
        update_fields = ["updated_at"]
        if name is not None:
            integration.name = name.strip()
            update_fields.append("name")
        if status_value is not None:
            integration.status = status_value
            update_fields.append("status")
        if description is not None:
            integration.description = description.strip()
            update_fields.append("description")
        if config_json is not None:
            integration.config_json = validate_integration_config(
                integration.integration_type,
                config_json,
            )
            update_fields.append("config_json")

        encrypted = dict(integration.encrypted_secrets or {})
        if remove_secret_keys:
            for key in remove_secret_keys:
                encrypted.pop(key, None)

        if secrets_map:
            encrypted, key_version = _encrypt_secrets_dict(
                cipher=cipher,
                organization_id=str(organization.id),
                record_id=str(integration.id),
                secrets_map=secrets_map,
                existing=encrypted,
            )
            integration.secret_key_version = key_version
            update_fields.append("secret_key_version")

        if remove_secret_keys or secrets_map:
            integration.encrypted_secrets = encrypted
            update_fields.append("encrypted_secrets")

        integration.save(update_fields=update_fields)
        record_audit_event(
            "integration.updated",
            organization=organization,
            actor=actor,
            resource_type="integration",
            resource_id=str(integration.id),
            metadata={"secret_keys": sorted(integration.encrypted_secrets.keys())},
        )
        return integration


def delete_integration(*, organization, integration: Integration, actor) -> None:
    """Elimina una integración de forma aislada por organización y registra auditoría."""
    with tenant_transaction(organization.id):
        integ_id = str(integration.id)
        integ_name = integration.name
        integration.delete()
        record_audit_event(
            "integration.deleted",
            organization=organization,
            actor=actor,
            resource_type="integration",
            resource_id=integ_id,
            metadata={"name": integ_name},
        )


def rotate_integration_secrets(*, organization, integration: Integration, actor) -> Integration:
    """Recifra todos los secretos almacenados con la clave activa actual."""
    cipher = get_secret_cipher()
    org_id = str(organization.id)
    rec_id = str(integration.id)

    with tenant_transaction(organization.id):
        rotated: dict[str, Any] = {}
        for field_name, enc_dict in (integration.encrypted_secrets or {}).items():
            payload = EncryptedPayload.from_dict(enc_dict)
            new_payload = cipher.rotate(
                payload,
                organization_id=org_id,
                record_id=rec_id,
                field_name=field_name,
            )
            rotated[field_name] = new_payload.to_dict()

        integration.encrypted_secrets = rotated
        integration.secret_key_version = cipher._provider.active_key_id
        integration.save(update_fields=["encrypted_secrets", "secret_key_version", "updated_at"])

        record_audit_event(
            "integration.secrets_rotated",
            organization=organization,
            actor=actor,
            resource_type="integration",
            resource_id=rec_id,
            metadata={
                "key_version": integration.secret_key_version,
                "secret_keys": sorted(rotated.keys()),
            },
        )
        return integration


def test_integration(*, organization, integration: Integration, actor) -> dict[str, Any]:
    """Ejecuta una prueba segura de conectividad o descifrado sobre el conector."""
    with tenant_transaction(organization.id):
        ok = False
        status_code: int | None = None
        message = ""

        try:
            secrets_map = decrypt_integration_secrets(integration)
            if integration.integration_type == IntegrationType.REST_API:
                base_url = str(integration.config_json.get("base_url", "")).strip()
                if not base_url:
                    raise ValidationError({"config_json": "Falta 'base_url' para probar REST API."})
                headers: dict[str, str] = {}
                if secrets_map.get("bearer_token"):
                    headers["Authorization"] = f"Bearer {secrets_map['bearer_token']}"
                elif secrets_map.get("api_key"):
                    headers["X-API-Key"] = secrets_map["api_key"]
                resp = safe_https_request(
                    method="GET",
                    url=base_url,
                    headers=headers,
                    timeout_seconds=10,
                )
                status_code = resp.status_code
                ok = 200 <= resp.status_code < 400
                message = f"Respuesta HTTPS {resp.status_code}"

            elif integration.integration_type == IntegrationType.WEBHOOK_OUTBOUND:
                target_url = str(integration.config_json.get("target_url", "")).strip()
                if not target_url:
                    raise ValidationError(
                        {"config_json": "Falta 'target_url' en webhook saliente."}
                    )
                raw_body = json.dumps({"event": "nexoflow.integration.test"}).encode("utf-8")
                signing_secret = secrets_map.get("signing_secret", "")
                headers = {"Content-Type": "application/json"}
                delivery_id = ""
                if signing_secret:
                    sig_headers = sign_webhook_payload(secret=signing_secret, raw_body=raw_body)
                    headers.update(sig_headers)
                    delivery_id = sig_headers[HEADER_DELIVERY]
                else:
                    delivery_id = f"test-{integration.id}"
                resp = safe_https_request(
                    method="POST",
                    url=target_url,
                    headers=headers,
                    body=raw_body,
                    timeout_seconds=10,
                )
                status_code = resp.status_code
                ok = 200 <= resp.status_code < 400
                message = f"Webhook respondido con HTTP {resp.status_code}"
                WebhookDeliveryLog.objects.create(
                    organization=organization,
                    direction=WebhookDirection.OUTBOUND,
                    integration=integration,
                    delivery_id=delivery_id,
                    target_url=target_url,
                    status_code=status_code,
                    succeeded=ok,
                    error_message="" if ok else message[:255],
                )

            elif integration.integration_type == IntegrationType.SMTP_EMAIL:
                recipient = str(
                    integration.config_json.get("test_recipient") or getattr(actor, "email", "")
                ).strip()
                validate_email(recipient)
                from_email = str(
                    integration.config_json.get("from_email") or settings.DEFAULT_FROM_EMAIL
                ).strip()
                EmailMessage(
                    subject="Prueba de conector SMTP - NexoFlow",
                    body="Prueba de conectividad completada correctamente.",
                    from_email=from_email,
                    to=[recipient],
                ).send(fail_silently=False)
                ok = True
                message = f"Correo de prueba enviado a {recipient}"

            elif integration.integration_type == IntegrationType.WEBHOOK_INBOUND:
                ok = True
                message = (
                    f"Configuración válida ({len(secrets_map)} secreto(s) verificados con AAD)."
                )
        except ValidationError:
            raise
        except (SSRFBlockedError, DjangoValidationError, OSError, RuntimeError, ValueError) as exc:
            ok = False
            message = str(redact_value(str(exc)))[:255]

        integration.last_tested_at = timezone.now()
        integration.last_test_ok = ok
        integration.last_test_message = message[:255]
        integration.status = IntegrationStatus.ACTIVE if ok else IntegrationStatus.ERROR
        integration.save(
            update_fields=[
                "last_tested_at",
                "last_test_ok",
                "last_test_message",
                "status",
                "updated_at",
            ]
        )
        record_audit_event(
            "integration.tested",
            organization=organization,
            actor=actor,
            resource_type="integration",
            resource_id=str(integration.id),
            metadata={"ok": ok, "status_code": status_code},
        )
        return {"ok": ok, "message": integration.last_test_message, "status_code": status_code}


def create_webhook_endpoint(
    *,
    organization,
    actor,
    name: str,
    workflow: Workflow,
    replay_window_seconds: int = 300,
) -> tuple[WebhookEndpoint, str]:
    """Crea un endpoint webhook entrante con secreto HMAC cifrado y lo retorna una vez."""
    if workflow.organization_id != organization.id:
        raise ValidationError({"workflow": "El workflow no pertenece a esta organización."})

    cipher = get_secret_cipher()
    public_token = secrets.token_urlsafe(24)
    plain_secret = f"whsec_{secrets.token_urlsafe(32)}"

    with tenant_transaction(organization.id):
        endpoint = WebhookEndpoint.objects.create(
            organization=organization,
            name=name.strip(),
            workflow=workflow,
            public_token=public_token,
            replay_window_seconds=replay_window_seconds,
            created_by=actor,
        )
        encrypted = cipher.encrypt(
            plain_secret,
            organization_id=str(organization.id),
            record_id=str(endpoint.id),
            field_name="signing_secret",
        )
        endpoint.encrypted_signing_secret = encrypted.to_dict()
        endpoint.save(update_fields=["encrypted_signing_secret", "updated_at"])

        record_audit_event(
            "webhook_endpoint.created",
            organization=organization,
            actor=actor,
            resource_type="webhook_endpoint",
            resource_id=str(endpoint.id),
            metadata={"workflow_id": str(workflow.id)},
        )
        return endpoint, plain_secret


def rotate_webhook_endpoint_secret(
    *,
    organization,
    endpoint: WebhookEndpoint,
    actor,
) -> tuple[WebhookEndpoint, str]:
    """Genera un nuevo secreto HMAC-SHA256 para el endpoint y lo cifra con AES-256-GCM."""
    cipher = get_secret_cipher()
    plain_secret = f"whsec_{secrets.token_urlsafe(32)}"

    with tenant_transaction(organization.id):
        encrypted = cipher.encrypt(
            plain_secret,
            organization_id=str(organization.id),
            record_id=str(endpoint.id),
            field_name="signing_secret",
        )
        endpoint.encrypted_signing_secret = encrypted.to_dict()
        endpoint.save(update_fields=["encrypted_signing_secret", "updated_at"])

        record_audit_event(
            "webhook_endpoint.secret_rotated",
            organization=organization,
            actor=actor,
            resource_type="webhook_endpoint",
            resource_id=str(endpoint.id),
        )
        return endpoint, plain_secret


def delete_webhook_endpoint(*, organization, endpoint: WebhookEndpoint, actor) -> None:
    """Elimina un endpoint webhook entrante de la organización."""
    with tenant_transaction(organization.id):
        endpoint_id = str(endpoint.id)
        endpoint.delete()
        record_audit_event(
            "webhook_endpoint.deleted",
            organization=organization,
            actor=actor,
            resource_type="webhook_endpoint",
            resource_id=endpoint_id,
        )


def ingest_inbound_webhook(
    *,
    org_id,
    public_token: str,
    raw_body: bytes,
    headers,
) -> dict[str, Any]:
    """Valida HMAC-SHA256, evita replay y dispara una ejecución idempotente."""
    if len(raw_body) > MAX_WEBHOOK_BODY_BYTES:
        raise ValidationError({"payload": "El cuerpo del webhook supera el límite de 256 KiB."})

    timestamp_header = str(headers.get(HEADER_TIMESTAMP, "")).strip()
    delivery_id = str(headers.get(HEADER_DELIVERY, "")).strip()
    signature_header = str(headers.get(HEADER_SIGNATURE, "")).strip()

    with tenant_transaction(org_id):
        endpoint = (
            WebhookEndpoint.objects.select_related("organization", "workflow")
            .for_organization(org_id)
            .filter(public_token=public_token, is_active=True)
            .first()
        )
        if endpoint is None:
            raise NotFound("Endpoint webhook no encontrado o inactivo.")

        cipher = get_secret_cipher()
        signing_secret = cipher.decrypt(
            EncryptedPayload.from_dict(endpoint.encrypted_signing_secret),
            organization_id=str(endpoint.organization_id),
            record_id=str(endpoint.id),
            field_name="signing_secret",
        )

        try:
            verify_webhook_signature(
                secret=signing_secret,
                raw_body=raw_body,
                timestamp_header=timestamp_header,
                delivery_id=delivery_id,
                signature_header=signature_header,
                max_age_seconds=endpoint.replay_window_seconds,
            )
        except WebhookSignatureError as exc:
            record_audit_event(
                "webhook.signature_rejected",
                organization=endpoint.organization,
                actor=None,
                resource_type="webhook_endpoint",
                resource_id=str(endpoint.id),
                metadata={"reason": str(exc)},
            )
            raise WebhookUnauthorizedError(str(exc)) from exc

        if (
            WebhookDeliveryLog.objects.for_organization(endpoint.organization_id)
            .filter(direction=WebhookDirection.INBOUND, delivery_id=delivery_id)
            .exists()
        ):
            raise WebhookReplayError("Este delivery_id ya fue procesado anteriormente.")

        if not raw_body.strip():
            payload: dict[str, Any] = {}
        else:
            try:
                parsed = json.loads(raw_body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValidationError(
                    {"payload": "El cuerpo del webhook debe ser JSON válido."}
                ) from exc
            if not isinstance(parsed, dict):
                raise ValidationError({"payload": "El cuerpo JSON debe ser un objeto clave/valor."})
            payload = parsed

        WebhookDeliveryLog.objects.create(
            organization=endpoint.organization,
            direction=WebhookDirection.INBOUND,
            webhook_endpoint=endpoint,
            delivery_id=delivery_id,
            status_code=status.HTTP_202_ACCEPTED,
            succeeded=True,
            request_metadata=redact_value({"payload_keys": sorted(payload.keys())}),
        )
        endpoint.last_triggered_at = timezone.now()
        endpoint.save(update_fields=["last_triggered_at", "updated_at"])

        from apps.execution.services import start_workflow_execution

        execution, _ = start_workflow_execution(
            organization=endpoint.organization,
            workflow=endpoint.workflow,
            actor=None,
            trigger_payload=payload,
            idempotency_key=f"webhook:{endpoint.id}:{delivery_id}",
        )

    execution.refresh_from_db()
    return {
        "accepted": True,
        "delivery_id": delivery_id,
        "execution_id": str(execution.id),
        "execution_status": execution.status,
    }
