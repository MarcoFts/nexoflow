"""Capa de cifrado autenticado versionado con soporte para rotación de claves y BYOK/KMS."""

import base64
import http.client
import json
import os
import secrets
from dataclasses import asdict, dataclass
from typing import Any, Protocol
from urllib.parse import urlparse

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


class KeyProvider(Protocol):
    """Contrato estándar para proveedores de claves maestras (Env, HashiCorp Vault, AWS KMS)."""

    provider_name: str
    active_key_id: str

    def wrap_key(self, plaintext_dek: bytes, *, aad: bytes) -> dict[str, str]:
        """Cifra (envuelve) una DEK de 256 bits usando la KEK del proveedor."""
        ...

    def unwrap_key(self, wrapped: dict[str, str], *, aad: bytes) -> bytes:
        """Descifra (desenvuelve) una DEK previamente envuelta por este proveedor."""
        ...


class EnvKeyProvider:
    """Proveedor de anillo de claves versionado respaldado por variables de entorno.

    En producción, esta interfaz puede sustituirse por un adaptador hacia KMS
    (AWS KMS, GCP KMS o HashiCorp Vault) manteniendo el mismo contrato.
    """

    provider_name = "env"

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

    def wrap_key(self, plaintext_dek: bytes, *, aad: bytes) -> dict[str, str]:
        """Envuelve una DEK con AES-256-GCM usando la KEK activa del entorno."""
        key_id = self.active_key_id
        kek = self.get_key(key_id)
        nonce = secrets.token_bytes(NONCE_BYTES)
        ciphertext = AESGCM(kek).encrypt(nonce, plaintext_dek, aad)
        return {
            "provider": self.provider_name,
            "key_id": key_id,
            "nonce": base64.urlsafe_b64encode(nonce).decode("ascii"),
            "ciphertext": base64.urlsafe_b64encode(ciphertext).decode("ascii"),
        }

    def unwrap_key(self, wrapped: dict[str, str], *, aad: bytes) -> bytes:
        """Desenvuelve una DEK cifrada con EnvKeyProvider."""
        key_id = str(wrapped.get("key_id", ""))
        kek = self.get_key(key_id)
        nonce = base64.urlsafe_b64decode(str(wrapped["nonce"]).encode("ascii"))
        ciphertext = base64.urlsafe_b64decode(str(wrapped["ciphertext"]).encode("ascii"))
        return AESGCM(kek).decrypt(nonce, ciphertext, aad)


class VaultTransitKeyProvider:
    """Proveedor KMS respaldado por HashiCorp Vault Transit Secrets Engine."""

    provider_name = "vault"

    def __init__(
        self,
        *,
        vault_addr: str,
        vault_token: str,
        transit_mount: str = "transit",
        key_name: str = "nexoflow-kek",
        http_transport: Any = None,
    ) -> None:
        if not vault_addr or not vault_token:
            raise ImproperlyConfigured(
                "Se requieren NEXOFLOW_VAULT_ADDR y NEXOFLOW_VAULT_TOKEN para Vault Transit."
            )
        self.vault_addr = vault_addr.rstrip("/")
        self.vault_token = vault_token
        self.transit_mount = transit_mount.strip("/") or "transit"
        self.key_name = key_name.strip() or "nexoflow-kek"
        self.active_key_id = f"vault:{self.transit_mount}/{self.key_name}"
        self._transport = http_transport or self._default_transport

    @classmethod
    def from_env(cls) -> "VaultTransitKeyProvider":
        """Construye el proveedor Vault Transit desde variables de entorno."""
        return cls(
            vault_addr=os.environ.get("NEXOFLOW_VAULT_ADDR", "").strip(),
            vault_token=os.environ.get("NEXOFLOW_VAULT_TOKEN", "").strip(),
            transit_mount=os.environ.get("NEXOFLOW_VAULT_TRANSIT_MOUNT", "transit").strip(),
            key_name=os.environ.get("NEXOFLOW_VAULT_KEY_NAME", "nexoflow-kek").strip(),
        )

    def _default_transport(self, url: str, body: dict[str, Any]) -> dict[str, Any]:
        """Ejecuta llamada HTTP POST JSON hacia Vault Transit API."""
        parsed = urlparse(url)
        if parsed.scheme not in {"https", "http"} or not parsed.hostname:
            raise ValueError("Esquema de URL inválido para Vault.")
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        conn_cls = (
            http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
        )
        conn = conn_cls(parsed.hostname, port=port, timeout=10)
        try:
            conn.request(
                "POST",
                path,
                body=json.dumps(body).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "X-Vault-Token": self.vault_token,
                },
            )
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8")
            if resp.status >= 400:
                raise RuntimeError(f"Vault Transit respondió HTTP {resp.status}")
            return json.loads(raw)
        finally:
            conn.close()

    def wrap_key(self, plaintext_dek: bytes, *, aad: bytes) -> dict[str, str]:
        """Envuelve una DEK llamando a /v1/{mount}/encrypt/{key_name}."""
        url = f"{self.vault_addr}/v1/{self.transit_mount}/encrypt/{self.key_name}"
        payload = {
            "plaintext": base64.b64encode(plaintext_dek).decode("ascii"),
            "context": base64.b64encode(aad).decode("ascii"),
        }
        response = self._transport(url, payload)
        ciphertext = response["data"]["ciphertext"]
        return {
            "provider": self.provider_name,
            "key_id": self.active_key_id,
            "ciphertext": str(ciphertext),
        }

    def unwrap_key(self, wrapped: dict[str, str], *, aad: bytes) -> bytes:
        """Desenvuelve una DEK llamando a /v1/{mount}/decrypt/{key_name}."""
        url = f"{self.vault_addr}/v1/{self.transit_mount}/decrypt/{self.key_name}"
        payload = {
            "ciphertext": str(wrapped["ciphertext"]),
            "context": base64.b64encode(aad).decode("ascii"),
        }
        response = self._transport(url, payload)
        plaintext_b64 = response["data"]["plaintext"]
        return base64.b64decode(str(plaintext_b64).encode("ascii"))


class AwsKmsKeyProvider:
    """Proveedor KMS respaldado por AWS KMS (importación diferida de boto3)."""

    provider_name = "aws_kms"

    def __init__(
        self,
        *,
        kms_key_id: str,
        region_name: str = "us-east-1",
        kms_client: Any = None,
    ) -> None:
        if not kms_key_id:
            raise ImproperlyConfigured("Falta NEXOFLOW_AWS_KMS_KEY_ID para AwsKmsKeyProvider.")
        self.active_key_id = kms_key_id.strip()
        self.region_name = region_name.strip() or "us-east-1"
        self._kms_client = kms_client

    @classmethod
    def from_env(cls) -> "AwsKmsKeyProvider":
        """Construye el proveedor AWS KMS desde variables de entorno."""
        return cls(
            kms_key_id=os.environ.get("NEXOFLOW_AWS_KMS_KEY_ID", "").strip(),
            region_name=os.environ.get("AWS_REGION", "us-east-1").strip(),
        )

    def _client(self) -> Any:
        if self._kms_client is not None:
            return self._kms_client
        try:
            import boto3  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ImproperlyConfigured(
                "boto3 no está instalado para usar AwsKmsKeyProvider."
            ) from exc
        self._kms_client = boto3.client("kms", region_name=self.region_name)
        return self._kms_client

    def wrap_key(self, plaintext_dek: bytes, *, aad: bytes) -> dict[str, str]:
        """Envuelve una DEK usando AWS KMS Encrypt con EncryptionContext."""
        resp = self._client().encrypt(
            KeyId=self.active_key_id,
            Plaintext=plaintext_dek,
            EncryptionContext={"aad": base64.b64encode(aad).decode("ascii")},
        )
        return {
            "provider": self.provider_name,
            "key_id": str(resp.get("KeyId", self.active_key_id)),
            "ciphertext": base64.b64encode(resp["CiphertextBlob"]).decode("ascii"),
        }

    def unwrap_key(self, wrapped: dict[str, str], *, aad: bytes) -> bytes:
        """Desenvuelve una DEK usando AWS KMS Decrypt."""
        resp = self._client().decrypt(
            CiphertextBlob=base64.b64decode(str(wrapped["ciphertext"]).encode("ascii")),
            EncryptionContext={"aad": base64.b64encode(aad).decode("ascii")},
        )
        return bytes(resp["Plaintext"])


def get_key_provider() -> KeyProvider:
    """Resuelve el KeyProvider activo según NEXOFLOW_KEY_PROVIDER (default: env)."""
    provider_name = os.environ.get("NEXOFLOW_KEY_PROVIDER", "env").strip().lower()
    if provider_name == "vault":
        return VaultTransitKeyProvider.from_env()
    if provider_name == "aws_kms":
        return AwsKmsKeyProvider.from_env()
    if provider_name == "env":
        return EnvKeyProvider.from_env()
    raise ImproperlyConfigured(f"NEXOFLOW_KEY_PROVIDER no soportado: {provider_name}")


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
