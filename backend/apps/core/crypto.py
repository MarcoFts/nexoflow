"""Capa de cifrado autenticado versionado con soporte para rotación de claves."""

import base64
import json
import os
import secrets
from dataclasses import asdict, dataclass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.core.exceptions import ImproperlyConfigured

ALGORITHM_AES_256_GCM = "AES-256-GCM"
NONCE_BYTES = 12
KEY_BYTES = 32


@dataclass(frozen=True)
class EncryptedPayload:
    """Representación estructurada de un secreto cifrado listo para persistencia."""

    key_id: str
    algorithm: str
    nonce: str
    ciphertext: str

    def to_dict(self) -> dict[str, str]:
        """Serializa la estructura a diccionario JSON."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, str]) -> "EncryptedPayload":
        """Reconstruye un EncryptedPayload validando los campos mínimos."""
        return cls(
            key_id=data["key_id"],
            algorithm=data["algorithm"],
            nonce=data["nonce"],
            ciphertext=data["ciphertext"],
        )


def _decode_key(raw_key: str) -> bytes:
    """Decodifica y valida que una clave tenga exactamente 256 bits (32 bytes)."""
    try:
        decoded = base64.urlsafe_b64decode(raw_key.encode("ascii"))
    except Exception as exc:  # noqa: BLE001
        raise ImproperlyConfigured("Clave de cifrado con formato base64 inválido.") from exc

    if len(decoded) != KEY_BYTES:
        raise ImproperlyConfigured(
            f"Cada clave de cifrado debe tener exactamente {KEY_BYTES} bytes (256 bits)."
        )
    return decoded


class EnvKeyProvider:
    """Proveedor de anillo de claves versionado respaldado por variables de entorno.

    En producción, esta interfaz puede sustituirse por un adaptador hacia KMS
    (AWS KMS, GCP KMS o HashiCorp Vault) manteniendo el mismo contrato.
    """

    def __init__(self, active_key_id: str, keyring: dict[str, bytes]) -> None:
        if not active_key_id or active_key_id not in keyring:
            raise ImproperlyConfigured(
                "NEXOFLOW_ACTIVE_KEY_ID debe existir dentro de NEXOFLOW_ENCRYPTION_KEYS_JSON."
            )
        self.active_key_id = active_key_id
        self._keyring = keyring

    @classmethod
    def from_env(cls) -> "EnvKeyProvider":
        """Carga el anillo de claves desde variables de entorno."""
        active_key_id = os.environ.get("NEXOFLOW_ACTIVE_KEY_ID", "").strip()
        raw_json = os.environ.get("NEXOFLOW_ENCRYPTION_KEYS_JSON", "").strip()
        if not active_key_id or not raw_json:
            raise ImproperlyConfigured(
                "Faltan NEXOFLOW_ACTIVE_KEY_ID o NEXOFLOW_ENCRYPTION_KEYS_JSON."
            )
        try:
            parsed = json.loads(raw_json)
        except json.JSONDecodeError as exc:
            raise ImproperlyConfigured(
                "NEXOFLOW_ENCRYPTION_KEYS_JSON no es un JSON válido."
            ) from exc

        if not isinstance(parsed, dict) or not parsed:
            raise ImproperlyConfigured(
                "NEXOFLOW_ENCRYPTION_KEYS_JSON debe ser un objeto {key_id: base64_key}."
            )

        keyring = {str(k): _decode_key(str(v)) for k, v in parsed.items()}
        return cls(active_key_id=active_key_id, keyring=keyring)

    def get_key(self, key_id: str) -> bytes:
        """Obtiene los bytes de la clave solicitada por su identificador de versión."""
        if key_id not in self._keyring:
            raise KeyError(f"Identificador de clave desconocido: {key_id}")
        return self._keyring[key_id]


def build_tenant_aad(organization_id: str, record_id: str, field_name: str) -> bytes:
    """Construye el AAD criptográfico vinculando el secreto a su organización y registro."""
    return f"{organization_id}:{record_id}:{field_name}".encode()


class TenantSecretCipher:
    """Cifrado autenticado AES-256-GCM con AAD multi-tenant y rotación sin downtime."""

    def __init__(self, key_provider: EnvKeyProvider) -> None:
        self._provider = key_provider

    def encrypt(
        self,
        plaintext: str,
        *,
        organization_id: str,
        record_id: str,
        field_name: str,
    ) -> EncryptedPayload:
        """Cifra un secreto en texto plano vinculándolo criptográficamente al tenant."""
        key_id = self._provider.active_key_id
        key = self._provider.get_key(key_id)
        nonce = secrets.token_bytes(NONCE_BYTES)
        aad = build_tenant_aad(organization_id, record_id, field_name)
        ciphertext = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), aad)
        return EncryptedPayload(
            key_id=key_id,
            algorithm=ALGORITHM_AES_256_GCM,
            nonce=base64.urlsafe_b64encode(nonce).decode("ascii"),
            ciphertext=base64.urlsafe_b64encode(ciphertext).decode("ascii"),
        )

    def decrypt(
        self,
        payload: EncryptedPayload,
        *,
        organization_id: str,
        record_id: str,
        field_name: str,
    ) -> str:
        """Descifra y verifica integridad y pertenencia al tenant mediante AAD."""
        if payload.algorithm != ALGORITHM_AES_256_GCM:
            raise ValueError(f"Algoritmo no soportado: {payload.algorithm}")
        key = self._provider.get_key(payload.key_id)
        nonce = base64.urlsafe_b64decode(payload.nonce.encode("ascii"))
        ciphertext = base64.urlsafe_b64decode(payload.ciphertext.encode("ascii"))
        aad = build_tenant_aad(organization_id, record_id, field_name)
        plaintext_bytes = AESGCM(key).decrypt(nonce, ciphertext, aad)
        return plaintext_bytes.decode("utf-8")

    def rotate(
        self,
        payload: EncryptedPayload,
        *,
        organization_id: str,
        record_id: str,
        field_name: str,
    ) -> EncryptedPayload:
        """Recifra un secreto existente usando la clave activa actual sin exponerlo."""
        if payload.key_id == self._provider.active_key_id:
            return payload
        plaintext = self.decrypt(
            payload,
            organization_id=organization_id,
            record_id=record_id,
            field_name=field_name,
        )
        return self.encrypt(
            plaintext,
            organization_id=organization_id,
            record_id=record_id,
            field_name=field_name,
        )
