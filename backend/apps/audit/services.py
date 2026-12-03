"""Servicios de registro de auditoría encadenada (tamper-evident) y SIEM."""

import hashlib
import json
from typing import Any

from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework.exceptions import ValidationError

from apps.audit.models import AuditLog, SIEMExportConfig
from apps.core.crypto import EnvKeyProvider, TenantSecretCipher
from apps.core.logging import redact_value
from apps.core.middleware import get_correlation_id
from apps.core.tenancy import tenant_transaction
from apps.integrations.ssrf import SSRFBlockedError, validate_url_syntax
from apps.organizations.models import Organization

GENESIS_PREV_HASH = "0" * 64


def compute_audit_entry_hash(
    *,
    org_id: str,
    sequence_number: int,
    prev_hash: str,
    action: str,
    resource_type: str,
    resource_id: str,
    actor_id: str,
    correlation_id: str,
    metadata: dict[str, Any],
) -> str:
    """Calcula el hash SHA-256 canónico que encadena la entrada con su predecesora."""
    payload = {
        "org_id": org_id,
        "sequence_number": sequence_number,
        "prev_hash": prev_hash,
        "action": action,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "actor_id": actor_id,
        "correlation_id": correlation_id,
        "metadata": metadata,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def record_audit_event(
    action: str,
    *,
    organization=None,
    actor=None,
    resource_type: str = "",
    resource_id: str = "",
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    """Registra un evento de auditoría redactando secretos y encadenando SHA-256."""
    safe_metadata = dict(redact_value(metadata or {}))
    user_model = get_user_model()
    actor_obj = actor if isinstance(actor, user_model) else None
    if actor is not None and actor_obj is None and getattr(actor, "api_key_id", None):
        safe_metadata.setdefault("api_key_id", str(actor.api_key_id))

    correlation_id = get_correlation_id() or ""
    res_id = str(resource_id) if resource_id else ""
    actor_id_str = str(actor_obj.id) if actor_obj is not None else ""

    if organization is None:
        entry_hash = compute_audit_entry_hash(
            org_id="",
            sequence_number=0,
            prev_hash=GENESIS_PREV_HASH,
            action=action,
            resource_type=resource_type,
            resource_id=res_id,
            actor_id=actor_id_str,
            correlation_id=correlation_id,
            metadata=safe_metadata,
        )
        return AuditLog.objects.create(
            organization=None,
            actor=actor_obj,
            action=action,
            resource_type=resource_type,
            resource_id=res_id,
            correlation_id=correlation_id,
            metadata=safe_metadata,
            sequence_number=0,
            prev_hash=GENESIS_PREV_HASH,
            entry_hash=entry_hash,
        )

    with tenant_transaction(organization.id):
        # Bloquear la fila de la organización serializa la numeración secuencial por tenant
        Organization.objects.select_for_update().filter(id=organization.id).first()
        last_entry = (
            AuditLog.objects.filter(organization_id=organization.id)
            .order_by("-sequence_number", "-created_at")
            .first()
        )
        next_seq = (last_entry.sequence_number + 1) if last_entry else 1
        prev_hash = (
            last_entry.entry_hash if (last_entry and last_entry.entry_hash) else GENESIS_PREV_HASH
        )
        entry_hash = compute_audit_entry_hash(
            org_id=str(organization.id),
            sequence_number=next_seq,
            prev_hash=prev_hash,
            action=action,
            resource_type=resource_type,
            resource_id=res_id,
            actor_id=actor_id_str,
            correlation_id=correlation_id,
            metadata=safe_metadata,
        )
        entry = AuditLog.objects.create(
            organization=organization,
            actor=actor_obj,
            action=action,
            resource_type=resource_type,
            resource_id=res_id,
            correlation_id=correlation_id,
            metadata=safe_metadata,
            sequence_number=next_seq,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
        )

        if SIEMExportConfig.objects.filter(
            organization_id=organization.id, is_active=True
        ).exists():
            from apps.audit.tasks import export_siem_event_task

            org_id_str = str(organization.id)
            entry_id_str = str(entry.id)
            transaction.on_commit(lambda: export_siem_event_task.delay(org_id_str, entry_id_str))

        return entry


def verify_audit_chain(organization_id) -> dict[str, Any]:
    """Verifica integridad criptográfica completa de la cadena AuditLog de una organización."""
    with tenant_transaction(organization_id):
        entries = list(
            AuditLog.objects.filter(organization_id=organization_id).order_by(
                "sequence_number", "created_at"
            )
        )
        expected_prev = GENESIS_PREV_HASH
        expected_seq = 1
        verified_count = 0

        for entry in entries:
            if entry.sequence_number != expected_seq:
                return {
                    "is_valid": False,
                    "total_entries": len(entries),
                    "verified_entries": verified_count,
                    "first_broken_id": str(entry.id),
                    "reason": (
                        f"Secuencia discontinua: esperado {expected_seq}, "
                        f"encontrado {entry.sequence_number}."
                    ),
                    "last_hash": expected_prev,
                }
            if entry.prev_hash != expected_prev:
                return {
                    "is_valid": False,
                    "total_entries": len(entries),
                    "verified_entries": verified_count,
                    "first_broken_id": str(entry.id),
                    "reason": "prev_hash no coincide con el hash de la entrada anterior.",
                    "last_hash": expected_prev,
                }

            recomputed = compute_audit_entry_hash(
                org_id=str(organization_id),
                sequence_number=entry.sequence_number,
                prev_hash=entry.prev_hash,
                action=entry.action,
                resource_type=entry.resource_type,
                resource_id=entry.resource_id,
                actor_id=str(entry.actor_id) if entry.actor_id else "",
                correlation_id=entry.correlation_id,
                metadata=entry.metadata or {},
            )
            if entry.entry_hash != recomputed:
                return {
                    "is_valid": False,
                    "total_entries": len(entries),
                    "verified_entries": verified_count,
                    "first_broken_id": str(entry.id),
                    "reason": "entry_hash alterado: el contenido no coincide con el sello SHA-256.",
                    "last_hash": expected_prev,
                }

            expected_prev = entry.entry_hash
            expected_seq += 1
            verified_count += 1

        return {
            "is_valid": True,
            "total_entries": len(entries),
            "verified_entries": verified_count,
            "first_broken_id": None,
            "reason": "Cadena criptográfica íntegra.",
            "last_hash": expected_prev,
        }


def create_siem_config(
    *,
    organization,
    actor,
    name: str,
    endpoint_url: str,
    signing_secret: str,
    siem_format: str,
) -> SIEMExportConfig:
    """Crea una configuración SIEM cifrando su secreto de firma HMAC."""
    try:
        validate_url_syntax(endpoint_url)
    except SSRFBlockedError as exc:
        raise ValidationError({"endpoint_url": str(exc)}) from exc

    cipher = TenantSecretCipher(EnvKeyProvider.from_env())
    with tenant_transaction(organization.id):
        if SIEMExportConfig.objects.for_organization(organization.id).filter(name=name).exists():
            raise ValidationError({"name": "Ya existe un conector SIEM con ese nombre."})
        config = SIEMExportConfig(
            organization=organization,
            name=name.strip(),
            endpoint_url=endpoint_url.strip(),
            siem_format=siem_format,
        )
        config.encrypted_signing_secret = cipher.encrypt(
            signing_secret,
            organization_id=str(organization.id),
            record_id=str(config.id),
            field_name="siem_signing_secret",
        ).to_dict()
        config.save()
        record_audit_event(
            "security.siem.created",
            organization=organization,
            actor=actor,
            resource_type="siem_export",
            resource_id=str(config.id),
            metadata={"name": config.name, "siem_format": config.siem_format},
        )
        return config


def delete_siem_config(*, organization, actor, config: SIEMExportConfig) -> None:
    """Elimina una configuración SIEM de la organización."""
    with tenant_transaction(organization.id):
        config_id = str(config.id)
        config_name = config.name
        config.delete()
        record_audit_event(
            "security.siem.deleted",
            organization=organization,
            actor=actor,
            resource_type="siem_export",
            resource_id=config_id,
            metadata={"name": config_name},
        )
