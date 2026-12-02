"""Pruebas de cifrado autenticado AES-256-GCM, AAD multi-tenant y rotación de claves."""

import base64
import secrets

import pytest
from cryptography.exceptions import InvalidTag
from django.core.exceptions import ImproperlyConfigured

from apps.core.crypto import EncryptedPayload, EnvKeyProvider, TenantSecretCipher


def _make_b64_key() -> str:
    """Genera una clave aleatoria de 256 bits codificada en base64 urlsafe."""
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")


def test_encrypt_decrypt_roundtrip():
    """Debe cifrar y descifrar correctamente un secreto con su AAD de organización."""
    provider = EnvKeyProvider(
        active_key_id="v1",
        keyring={"v1": base64.urlsafe_b64decode(_make_b64_key())},
    )
    cipher = TenantSecretCipher(provider)

    payload = cipher.encrypt(
        "sk-secret-value-123",
        organization_id="org-1",
        record_id="int-1",
        field_name="api_key",
    )
    assert payload.key_id == "v1"
    assert payload.ciphertext != "sk-secret-value-123"

    decrypted = cipher.decrypt(
        payload,
        organization_id="org-1",
        record_id="int-1",
        field_name="api_key",
    )
    assert decrypted == "sk-secret-value-123"


def test_decrypt_rejects_cross_tenant_aad_mismatch():
    """Debe rechazar el descifrado si cambia organization_id en el AAD."""
    provider = EnvKeyProvider(
        active_key_id="v1",
        keyring={"v1": base64.urlsafe_b64decode(_make_b64_key())},
    )
    cipher = TenantSecretCipher(provider)
    payload = cipher.encrypt(
        "secreto-org-1",
        organization_id="org-1",
        record_id="rec-1",
        field_name="token",
    )

    with pytest.raises(InvalidTag):
        cipher.decrypt(
            payload,
            organization_id="org-2",
            record_id="rec-1",
            field_name="token",
        )


def test_decrypt_rejects_tampered_ciphertext():
    """Debe rechazar cualquier manipulación del ciphertext."""
    provider = EnvKeyProvider(
        active_key_id="v1",
        keyring={"v1": base64.urlsafe_b64decode(_make_b64_key())},
    )
    cipher = TenantSecretCipher(provider)
    payload = cipher.encrypt(
        "secreto-intacto",
        organization_id="org-1",
        record_id="rec-1",
        field_name="token",
    )
    raw = bytearray(base64.urlsafe_b64decode(payload.ciphertext))
    raw[0] ^= 0xFF
    tampered = EncryptedPayload(
        key_id=payload.key_id,
        algorithm=payload.algorithm,
        nonce=payload.nonce,
        ciphertext=base64.urlsafe_b64encode(bytes(raw)).decode("ascii"),
    )

    with pytest.raises(InvalidTag):
        cipher.decrypt(
            tampered,
            organization_id="org-1",
            record_id="rec-1",
            field_name="token",
        )


def test_key_rotation_reencrypts_to_active_key():
    """Debe rotar un payload cifrado con v1 hacia la clave activa v2."""
    k1 = base64.urlsafe_b64decode(_make_b64_key())
    k2 = base64.urlsafe_b64decode(_make_b64_key())

    cipher_v1 = TenantSecretCipher(EnvKeyProvider(active_key_id="v1", keyring={"v1": k1}))
    payload_v1 = cipher_v1.encrypt(
        "credencial-critica",
        organization_id="org-1",
        record_id="rec-9",
        field_name="webhook_secret",
    )

    cipher_v2 = TenantSecretCipher(EnvKeyProvider(active_key_id="v2", keyring={"v1": k1, "v2": k2}))
    payload_v2 = cipher_v2.rotate(
        payload_v1,
        organization_id="org-1",
        record_id="rec-9",
        field_name="webhook_secret",
    )

    assert payload_v2.key_id == "v2"
    assert (
        cipher_v2.decrypt(
            payload_v2,
            organization_id="org-1",
            record_id="rec-9",
            field_name="webhook_secret",
        )
        == "credencial-critica"
    )


def test_key_provider_rejects_missing_active_key():
    """Debe fallar explícitamente si la clave activa no está en el anillo."""
    with pytest.raises(ImproperlyConfigured):
        EnvKeyProvider(active_key_id="v99", keyring={"v1": secrets.token_bytes(32)})
