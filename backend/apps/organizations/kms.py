"""Servicio de Envelope Encryption (BYOK / KMS) por organización."""

import base64
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.utils import timezone

from apps.audit.services import record_audit_event
from apps.core.crypto import (
    ALGORITHM_AES_256_GCM,
    KEY_BYTES,
    NONCE_BYTES,
    EncryptedPayload,
    KeyProvider,
    build_tenant_aad,
    get_key_provider,
)
from apps.core.tenancy import tenant_transaction
from apps.organizations.models import KeyEnvelopeStatus, OrganizationKeyEnvelope


def _dek_aad(organization_id: str, key_version: int) -> bytes:
    """Construye el AAD criptográfico de envoltura para la DEK de una organización."""
    return f"org-dek:{organization_id}:v{key_version}".encode()


def _parse_dek_version(key_id: str) -> int:
    """Extrae la versión numérica de un key_id con formato 'dek:vN'."""
    if not key_id.startswith("dek:v"):
        raise ValueError(f"Identificador de DEK inválido: {key_id}")
    return int(key_id.removeprefix("dek:v"))


def get_or_create_active_envelope(
    organization,
    *,
    provider: KeyProvider | None = None,
) -> OrganizationKeyEnvelope:
    """Obtiene la DEK activa de la organización o genera v1 si aún no existe."""
    active_provider = provider or get_key_provider()
    with tenant_transaction(organization.id):
        existing = (
            OrganizationKeyEnvelope.objects.for_organization(organization.id)
            .filter(status=KeyEnvelopeStatus.ACTIVE)
            .order_by("-key_version")
            .first()
        )
        if existing is not None:
            return existing

        revoked = (
            OrganizationKeyEnvelope.objects.for_organization(organization.id)
            .filter(status=KeyEnvelopeStatus.REVOKED)
            .exists()
        )
        if revoked:
            raise ValueError("La clave DEK de la organización fue revocada (crypto-shredded).")

        latest = (
            OrganizationKeyEnvelope.objects.for_organization(organization.id)
            .order_by("-key_version")
            .first()
        )
        next_version = (latest.key_version + 1) if latest else 1
        dek = secrets.token_bytes(KEY_BYTES)
        wrapped = active_provider.wrap_key(dek, aad=_dek_aad(str(organization.id), next_version))
        return OrganizationKeyEnvelope.objects.create(
            organization=organization,
            key_version=next_version,
            kms_provider=active_provider.provider_name,
            kek_key_id=str(wrapped.get("key_id", active_provider.active_key_id)),
            wrapped_dek_json=wrapped,
            status=KeyEnvelopeStatus.ACTIVE,
        )


def _unwrap_envelope_dek(
    organization,
    envelope: OrganizationKeyEnvelope,
    *,
    provider: KeyProvider | None = None,
) -> bytes:
    """Desenvuelve la DEK validando que el sobre no haya sido revocado (crypto-shredded)."""
    if envelope.status == KeyEnvelopeStatus.REVOKED or not envelope.wrapped_dek_json:
        raise ValueError("La clave DEK de la organización fue revocada (crypto-shredded).")
    active_provider = provider or get_key_provider()
    return active_provider.unwrap_key(
        envelope.wrapped_dek_json,
        aad=_dek_aad(str(organization.id), envelope.key_version),
    )


def encrypt_with_org_dek(
    organization,
    plaintext: str,
    *,
    record_id: str,
    field_name: str,
    provider: KeyProvider | None = None,
) -> EncryptedPayload:
    """Cifra un secreto usando la DEK activa de la organización (AES-256-GCM)."""
    envelope = get_or_create_active_envelope(organization, provider=provider)
    dek = _unwrap_envelope_dek(organization, envelope, provider=provider)
    nonce = secrets.token_bytes(NONCE_BYTES)
    aad = build_tenant_aad(str(organization.id), record_id, field_name)
    ciphertext = AESGCM(dek).encrypt(nonce, plaintext.encode("utf-8"), aad)
    return EncryptedPayload(
        key_id=f"dek:v{envelope.key_version}",
        algorithm=ALGORITHM_AES_256_GCM,
        nonce=base64.urlsafe_b64encode(nonce).decode("ascii"),
        ciphertext=base64.urlsafe_b64encode(ciphertext).decode("ascii"),
    )


def decrypt_with_org_dek(
    organization,
    payload: EncryptedPayload,
    *,
    record_id: str,
    field_name: str,
    provider: KeyProvider | None = None,
) -> str:
    """Descifra un secreto usando la versión de DEK indicada en payload.key_id."""
    if payload.algorithm != ALGORITHM_AES_256_GCM:
        raise ValueError(f"Algoritmo no soportado: {payload.algorithm}")
    version = _parse_dek_version(payload.key_id)
    with tenant_transaction(organization.id):
        envelope = (
            OrganizationKeyEnvelope.objects.for_organization(organization.id)
            .filter(key_version=version)
            .first()
        )
        if envelope is None:
            raise KeyError(f"Versión de DEK no encontrada: v{version}")
    dek = _unwrap_envelope_dek(organization, envelope, provider=provider)
    nonce = base64.urlsafe_b64decode(payload.nonce.encode("ascii"))
    ciphertext = base64.urlsafe_b64decode(payload.ciphertext.encode("ascii"))
    aad = build_tenant_aad(str(organization.id), record_id, field_name)
    return AESGCM(dek).decrypt(nonce, ciphertext, aad).decode("utf-8")


def rotate_org_dek(
    organization,
    *,
    actor,
    provider: KeyProvider | None = None,
) -> OrganizationKeyEnvelope:
    """Rota la DEK activa de la organización preservando versiones anteriores para lectura."""
    active_provider = provider or get_key_provider()
    now = timezone.now()
    with tenant_transaction(organization.id):
        latest = (
            OrganizationKeyEnvelope.objects.select_for_update()
            .for_organization(organization.id)
            .order_by("-key_version")
            .first()
        )
        if latest and latest.status == KeyEnvelopeStatus.REVOKED:
            raise ValueError("No es posible rotar una organización con crypto-shredding activo.")

        OrganizationKeyEnvelope.objects.for_organization(organization.id).filter(
            status=KeyEnvelopeStatus.ACTIVE
        ).update(status=KeyEnvelopeStatus.ROTATED, rotated_at=now)

        next_version = (latest.key_version + 1) if latest else 1
        dek = secrets.token_bytes(KEY_BYTES)
        wrapped = active_provider.wrap_key(dek, aad=_dek_aad(str(organization.id), next_version))
        envelope = OrganizationKeyEnvelope.objects.create(
            organization=organization,
            key_version=next_version,
            kms_provider=active_provider.provider_name,
            kek_key_id=str(wrapped.get("key_id", active_provider.active_key_id)),
            wrapped_dek_json=wrapped,
            status=KeyEnvelopeStatus.ACTIVE,
        )
        record_audit_event(
            "security.kms.dek_rotated",
            organization=organization,
            actor=actor,
            resource_type="key_envelope",
            resource_id=str(envelope.id),
            metadata={
                "key_version": envelope.key_version,
                "kms_provider": envelope.kms_provider,
            },
        )
        return envelope


def crypto_shred_organization(organization, *, actor) -> int:
    """Revoca y destruye todas las DEK envueltas de la organización (crypto-shredding)."""
    now = timezone.now()
    with tenant_transaction(organization.id):
        updated_count = OrganizationKeyEnvelope.objects.for_organization(organization.id).update(
            status=KeyEnvelopeStatus.REVOKED,
            wrapped_dek_json={},
            revoked_at=now,
        )
        record_audit_event(
            "security.kms.crypto_shredded",
            organization=organization,
            actor=actor,
            resource_type="organization",
            resource_id=str(organization.id),
            metadata={"revoked_envelopes": updated_count},
        )
        return updated_count
