"""Servicios criptográficos y de dominio para MFA nativo (TOTP, Recovery Codes y WebAuthn)."""

import base64
import contextlib
import hashlib
import hmac
import json
import secrets
import struct
import threading
import time
from typing import Any
from urllib.parse import quote

import redis
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.audit.services import record_audit_event
from apps.core.crypto import EncryptedPayload, EnvKeyProvider, TenantSecretCipher
from apps.identity.models import MFADeviceType, MFARecoveryCode, UserMFADevice

_CHALLENGE_TTL_SECONDS = 300
_LOCAL_CHALLENGES: dict[str, tuple[float, dict[str, Any]]] = {}
_CHALLENGE_LOCK = threading.Lock()


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64url_decode(value: str) -> bytes:
    padded = value + "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def _get_redis_client() -> redis.Redis:
    return redis.Redis.from_url(
        settings.REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )


def generate_totp_secret() -> str:
    """Genera un secreto Base32 de 160 bits para TOTP RFC 6238."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def build_otpauth_uri(*, email: str, secret: str, issuer: str = "NexoFlow") -> str:
    """Construye la URI estándar otpauth:// para aplicaciones autenticadoras."""
    label = quote(f"{issuer}:{email}")
    issuer_q = quote(issuer)
    return f"otpauth://totp/{label}?secret={secret}&issuer={issuer_q}&algorithm=SHA1&digits=6&period=30"


def generate_totp_code(secret: str, *, for_time: int | None = None, step: int = 30) -> str:
    """Calcula el código TOTP de 6 dígitos conforme a RFC 6238."""
    normalized = secret.strip().upper().replace(" ", "")
    padded = normalized + "=" * (-len(normalized) % 8)
    key = base64.b32decode(padded.encode("ascii"))
    counter = int((for_time if for_time is not None else time.time()) // step)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, "sha1").digest()
    offset = digest[-1] & 0x0F
    code_int = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{code_int % 1_000_000:06d}"


def verify_totp_code(
    secret: str,
    code: str,
    *,
    for_time: int | None = None,
    window: int = 1,
) -> bool:
    """Valida un código TOTP de 6 dígitos con ventana de tolerancia ±30s."""
    cleaned = code.strip().replace(" ", "")
    if len(cleaned) != 6 or not cleaned.isdigit():
        return False
    now_ts = int(for_time if for_time is not None else time.time())
    for delta in range(-window, window + 1):
        expected = generate_totp_code(secret, for_time=now_ts + (delta * 30))
        if hmac.compare_digest(expected, cleaned):
            return True
    return False


def _hash_recovery_code(raw_code: str) -> str:
    normalized = raw_code.strip().upper().replace("-", "")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def generate_recovery_codes(*, user, count: int = 8) -> list[str]:
    """Genera nuevos códigos de respaldo de un solo uso (reemplaza los anteriores)."""
    MFARecoveryCode.objects.filter(user=user).delete()
    plain_codes: list[str] = []
    records: list[MFARecoveryCode] = []
    for _ in range(count):
        part_a = secrets.token_hex(2).upper()
        part_b = secrets.token_hex(2).upper()
        raw_code = f"{part_a}-{part_b}"
        plain_codes.append(raw_code)
        records.append(MFARecoveryCode(user=user, code_hash=_hash_recovery_code(raw_code)))
    MFARecoveryCode.objects.bulk_create(records)
    return plain_codes


def consume_recovery_code(*, user, raw_code: str) -> bool:
    """Consume un código de respaldo válido de un solo uso."""
    code_hash = _hash_recovery_code(raw_code)
    with transaction.atomic():
        record = (
            MFARecoveryCode.objects.select_for_update()
            .filter(user=user, code_hash=code_hash, used_at__isnull=True)
            .first()
        )
        if record is None:
            return False
        record.used_at = timezone.now()
        record.save(update_fields=["used_at", "updated_at"])
        return True


def issue_webauthn_challenge(*, user_id: str, purpose: str) -> str:
    """Emite un challenge criptográfico de un solo uso en Redis (TTL 300s)."""
    challenge = _b64url_encode(secrets.token_bytes(32))
    key = f"nexoflow:webauthn:{purpose}:{challenge}"
    payload = json.dumps({"user_id": str(user_id), "purpose": purpose})

    client: redis.Redis | None = None
    try:
        client = _get_redis_client()
        client.setex(key, _CHALLENGE_TTL_SECONDS, payload)
    except Exception:  # noqa: BLE001
        with _CHALLENGE_LOCK:
            _LOCAL_CHALLENGES[key] = (
                time.monotonic() + _CHALLENGE_TTL_SECONDS,
                {"user_id": str(user_id), "purpose": purpose},
            )
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()
    return challenge


def pop_webauthn_challenge(*, challenge: str, expected_purpose: str) -> dict[str, Any]:
    """Recupera y elimina de forma atómica un challenge WebAuthn vigente."""
    key = f"nexoflow:webauthn:{expected_purpose}:{challenge}"
    raw_value: str | None = None
    client: redis.Redis | None = None
    try:
        client = _get_redis_client()
        raw_value = client.get(key)
        if raw_value:
            client.delete(key)
    except Exception:  # noqa: BLE001
        raw_value = None
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()

    if raw_value:
        return json.loads(raw_value)

    with _CHALLENGE_LOCK:
        item = _LOCAL_CHALLENGES.pop(key, None)
    if item is None:
        raise ValidationError({"challenge": "Challenge WebAuthn inválido o expirado."})
    expires_at, data = item
    if time.monotonic() > expires_at:
        raise ValidationError({"challenge": "Challenge WebAuthn expirado."})
    return data


def verify_webauthn_assertion(
    *,
    device: UserMFADevice,
    client_data_json_b64: str,
    authenticator_data_b64: str,
    signature_b64: str,
    expected_purpose: str = "auth",
) -> None:
    """Verifica firma WebAuthn (ECDSA P-256 / RSA) y contador monotónico anti-clonación."""
    try:
        client_data_bytes = _b64url_decode(client_data_json_b64)
        client_data = json.loads(client_data_bytes.decode("utf-8"))
        auth_data_bytes = _b64url_decode(authenticator_data_b64)
        signature_bytes = _b64url_decode(signature_b64)
    except Exception as exc:  # noqa: BLE001
        raise ValidationError({"assertion": "Formato WebAuthn inválido."}) from exc

    if client_data.get("type") != "webauthn.get":
        raise ValidationError({"assertion": "Tipo de evento WebAuthn inválido."})

    challenge = str(client_data.get("challenge", ""))
    challenge_data = pop_webauthn_challenge(challenge=challenge, expected_purpose=expected_purpose)
    if str(challenge_data.get("user_id")) != str(device.user_id):
        raise ValidationError({"assertion": "El challenge WebAuthn no pertenece al usuario."})

    if len(auth_data_bytes) < 37:
        raise ValidationError({"assertion": "authenticatorData demasiado corto."})

    flags = auth_data_bytes[32]
    if not (flags & 0x01):
        raise ValidationError({"assertion": "Presencia de usuario (UP) no verificada."})

    sign_count = struct.unpack(">I", auth_data_bytes[33:37])[0]
    if device.sign_count > 0 and sign_count <= device.sign_count:
        raise ValidationError(
            {"assertion": "Contador WebAuthn inválido (posible credencial clonada)."}
        )

    client_data_hash = hashlib.sha256(client_data_bytes).digest()
    signed_payload = auth_data_bytes + client_data_hash

    public_key = serialization.load_pem_public_key(device.public_key_pem.encode("utf-8"))
    try:
        if isinstance(public_key, ec.EllipticCurvePublicKey):
            public_key.verify(signature_bytes, signed_payload, ec.ECDSA(hashes.SHA256()))
        elif isinstance(public_key, rsa.RSAPublicKey):
            public_key.verify(
                signature_bytes,
                signed_payload,
                padding.PKCS1v15(),
                hashes.SHA256(),
            )
        else:
            raise ValidationError({"assertion": "Tipo de clave pública WebAuthn no soportado."})
    except InvalidSignature as exc:
        raise ValidationError({"assertion": "Firma WebAuthn inválida."}) from exc

    device.sign_count = max(sign_count, device.sign_count + 1)
    device.last_used_at = timezone.now()
    device.save(update_fields=["sign_count", "last_used_at", "updated_at"])


def enroll_totp_device(*, user, name: str = "Authenticator") -> tuple[UserMFADevice, str, str]:
    """Crea un dispositivo TOTP pendiente de confirmación con secreto cifrado AES-256-GCM."""
    secret = generate_totp_secret()
    cipher = TenantSecretCipher(EnvKeyProvider.from_env())
    device = UserMFADevice(
        user=user,
        name=name.strip() or "Authenticator",
        device_type=MFADeviceType.TOTP,
        is_verified=False,
    )
    device.encrypted_secret = cipher.encrypt(
        secret,
        organization_id=f"user:{user.id}",
        record_id=str(device.id),
        field_name="mfa_totp_secret",
    ).to_dict()
    device.save()
    uri = build_otpauth_uri(email=user.email, secret=secret)
    return device, secret, uri


def confirm_totp_device(*, user, device_id, code: str) -> tuple[UserMFADevice, list[str]]:
    """Confirma un dispositivo TOTP verificando su primer código y genera códigos de respaldo."""
    device = UserMFADevice.objects.filter(
        id=device_id,
        user=user,
        device_type=MFADeviceType.TOTP,
    ).first()
    if device is None:
        raise NotFound("Dispositivo TOTP no encontrado.")

    cipher = TenantSecretCipher(EnvKeyProvider.from_env())
    secret = cipher.decrypt(
        EncryptedPayload.from_dict(device.encrypted_secret),
        organization_id=f"user:{user.id}",
        record_id=str(device.id),
        field_name="mfa_totp_secret",
    )
    if not verify_totp_code(secret, code):
        raise ValidationError({"code": "Código TOTP inválido."})

    device.is_verified = True
    device.last_used_at = timezone.now()
    device.save(update_fields=["is_verified", "last_used_at", "updated_at"])

    recovery_codes = generate_recovery_codes(user=user)
    record_audit_event(
        "auth.mfa.enrolled",
        actor=user,
        resource_type="mfa_device",
        resource_id=str(device.id),
        metadata={"device_type": MFADeviceType.TOTP},
    )
    return device, recovery_codes


def register_webauthn_device(
    *,
    user,
    name: str,
    challenge: str,
    credential_id: str,
    public_key_pem: str,
    sign_count: int = 0,
) -> tuple[UserMFADevice, list[str]]:
    """Registra una Passkey / WebAuthn validando el challenge de registro."""
    challenge_data = pop_webauthn_challenge(challenge=challenge, expected_purpose="register")
    if str(challenge_data.get("user_id")) != str(user.id):
        raise ValidationError({"challenge": "Challenge de registro inválido para este usuario."})

    # Validar que la clave pública PEM sea parseable
    try:
        serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise ValidationError({"public_key_pem": "Clave pública PEM inválida."}) from exc

    device = UserMFADevice.objects.create(
        user=user,
        name=name.strip() or "Passkey",
        device_type=MFADeviceType.WEBAUTHN,
        credential_id=credential_id.strip(),
        public_key_pem=public_key_pem.strip(),
        sign_count=max(0, int(sign_count)),
        is_verified=True,
        last_used_at=timezone.now(),
    )
    recovery_codes = (
        []
        if MFARecoveryCode.objects.filter(user=user, used_at__isnull=True).exists()
        else generate_recovery_codes(user=user)
    )
    record_audit_event(
        "auth.mfa.enrolled",
        actor=user,
        resource_type="mfa_device",
        resource_id=str(device.id),
        metadata={"device_type": MFADeviceType.WEBAUTHN},
    )
    return device, recovery_codes


def verify_user_mfa_factor(
    *,
    user,
    code: str = "",
    recovery_code: str = "",
    webauthn_assertion: dict[str, Any] | None = None,
    purpose: str = "auth",
) -> str:
    """Verifica un segundo factor MFA del usuario y retorna el método utilizado."""
    if webauthn_assertion:
        cred_id = str(webauthn_assertion.get("credential_id", "")).strip()
        device = UserMFADevice.objects.filter(
            user=user,
            device_type=MFADeviceType.WEBAUTHN,
            credential_id=cred_id,
            is_verified=True,
        ).first()
        if device is None:
            raise ValidationError({"credential_id": "Passkey no registrada o no verificada."})
        verify_webauthn_assertion(
            device=device,
            client_data_json_b64=str(webauthn_assertion.get("client_data_json", "")),
            authenticator_data_b64=str(webauthn_assertion.get("authenticator_data", "")),
            signature_b64=str(webauthn_assertion.get("signature", "")),
            expected_purpose=purpose,
        )
        return "webauthn"

    if recovery_code.strip():
        if consume_recovery_code(user=user, raw_code=recovery_code):
            return "recovery_code"
        raise ValidationError({"recovery_code": "Código de respaldo inválido o ya utilizado."})

    cleaned_code = code.strip()
    if not cleaned_code:
        raise ValidationError({"code": "Debes ingresar un código MFA o assertion WebAuthn."})

    cipher = TenantSecretCipher(EnvKeyProvider.from_env())
    totp_devices = UserMFADevice.objects.filter(
        user=user,
        device_type=MFADeviceType.TOTP,
        is_verified=True,
    )
    for device in totp_devices:
        secret = cipher.decrypt(
            EncryptedPayload.from_dict(device.encrypted_secret),
            organization_id=f"user:{user.id}",
            record_id=str(device.id),
            field_name="mfa_totp_secret",
        )
        if verify_totp_code(secret, cleaned_code):
            device.last_used_at = timezone.now()
            device.save(update_fields=["last_used_at", "updated_at"])
            return "totp"

    raise ValidationError({"code": "Código MFA inválido."})


def delete_mfa_device(*, user, device_id) -> None:
    """Elimina un dispositivo MFA perteneciente al usuario autenticado."""
    device = UserMFADevice.objects.filter(id=device_id, user=user).first()
    if device is None:
        raise NotFound("Dispositivo MFA no encontrado.")
    dev_type = device.device_type
    dev_id = str(device.id)
    device.delete()
    record_audit_event(
        "auth.mfa.removed",
        actor=user,
        resource_type="mfa_device",
        resource_id=dev_id,
        metadata={"device_type": dev_type},
    )
