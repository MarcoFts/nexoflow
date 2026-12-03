"""PII Vault reversible cifrado AES-256-GCM en Redis con TTL estricto."""

import contextlib
import json
import re
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any

import redis
from django.conf import settings

from apps.core.crypto import EncryptedPayload, EnvKeyProvider, TenantSecretCipher

PII_VAULT_TTL_SECONDS = 180

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_RUT_RE = re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]\b")
_IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,26}\b")
_CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_PHONE_RE = re.compile(r"(?<!\w)(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?){2,4}\d{3,4}(?!\w)")

# Respaldo cifrado en memoria cuando Redis no está disponible en pruebas aisladas
_LOCAL_VAULT_LOCK = threading.Lock()
_LOCAL_VAULT_FALLBACK: dict[str, tuple[float, str]] = {}


def _is_valid_rut(raw_rut: str) -> bool:
    """Valida dígito verificador de RUT chileno mediante algoritmo Módulo 11."""
    cleaned = raw_rut.replace(".", "").replace("-", "").upper()
    if len(cleaned) < 8:
        return False
    body, dv = cleaned[:-1], cleaned[-1]
    if not body.isdigit():
        return False
    total = 0
    factor = 2
    for ch in reversed(body):
        total += int(ch) * factor
        factor = 2 if factor == 7 else factor + 1
    remainder = 11 - (total % 11)
    expected = "0" if remainder == 11 else ("K" if remainder == 10 else str(remainder))
    return dv == expected


def _is_valid_luhn(raw_card: str) -> bool:
    """Valida número de tarjeta bancaria mediante algoritmo de Luhn."""
    digits = [int(ch) for ch in raw_card if ch.isdigit()]
    if len(digits) < 13 or len(digits) > 19:
        return False
    checksum = 0
    parity = len(digits) % 2
    for idx, digit in enumerate(digits):
        val = digit
        if idx % 2 == parity:
            val *= 2
            if val > 9:
                val -= 9
        checksum += val
    return checksum % 10 == 0


def _vault_redis_key(organization_id: str, vault_id: str) -> str:
    """Construye la clave Redis aislada por organización para el PII Vault."""
    return f"nexoflow:piivault:{organization_id}:{vault_id}"


def _get_redis_client() -> redis.Redis:
    """Crea cliente Redis de corta latencia para el PII Vault."""
    return redis.Redis.from_url(
        settings.REDIS_URL,
        socket_connect_timeout=1.5,
        socket_timeout=1.5,
        decode_responses=True,
    )


@dataclass(frozen=True)
class PIIProtectionResult:
    """Resultado de protección PII sin exponer valores sensibles en logs."""

    protected_text: str
    vault_id: str | None
    entities_counts: dict[str, int]
    mode: str


def _detect_spans(text: str) -> list[tuple[int, int, str, str]]:
    """Detecta spans PII no solapados en orden determinista de prioridad."""
    candidates: list[tuple[int, int, str, str]] = []

    for m in _EMAIL_RE.finditer(text):
        candidates.append((m.start(), m.end(), "EMAIL", m.group(0)))

    for m in _RUT_RE.finditer(text):
        if _is_valid_rut(m.group(0)):
            candidates.append((m.start(), m.end(), "RUT", m.group(0)))

    for m in _IBAN_RE.finditer(text):
        candidates.append((m.start(), m.end(), "IBAN", m.group(0)))

    for m in _CARD_RE.finditer(text):
        if _is_valid_luhn(m.group(0)):
            candidates.append((m.start(), m.end(), "CARD", m.group(0)))

    for m in _PHONE_RE.finditer(text):
        digits_only = "".join(ch for ch in m.group(0) if ch.isdigit())
        if 9 <= len(digits_only) <= 15:
            candidates.append((m.start(), m.end(), "PHONE", m.group(0)))

    # Ordenar por inicio y resolver solapamientos conservando la primera coincidencia
    candidates.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    accepted: list[tuple[int, int, str, str]] = []
    last_end = -1
    for span in candidates:
        if span[0] >= last_end:
            accepted.append(span)
            last_end = span[1]
    return accepted


def protect_pii_text(
    text: str,
    *,
    mode: str,
    organization_id: str,
) -> PIIProtectionResult:
    """Enmascara o tokeniza entidades PII antes de invocar proveedores LLM externos."""
    if mode == "off" or not text:
        return PIIProtectionResult(
            protected_text=text,
            vault_id=None,
            entities_counts={},
            mode=mode or "off",
        )

    spans = _detect_spans(text)
    if not spans:
        return PIIProtectionResult(
            protected_text=text,
            vault_id=None,
            entities_counts={},
            mode=mode,
        )

    counts: dict[str, int] = {}
    token_map: dict[str, str] = {}
    parts: list[str] = []
    cursor = 0

    for start, end, kind, original in spans:
        parts.append(text[cursor:start])
        next_idx = counts.get(kind, 0) + 1
        counts[kind] = next_idx
        if mode == "mask_irreversible":
            replacement = f"[{kind}_REDACTED]"
        else:
            replacement = f"[{kind}_{next_idx}]"
            token_map[replacement] = original
        parts.append(replacement)
        cursor = end

    parts.append(text[cursor:])
    protected_text = "".join(parts)
    entities_counts = {k.lower(): v for k, v in counts.items()}

    if mode != "vault_reversible":
        return PIIProtectionResult(
            protected_text=protected_text,
            vault_id=None,
            entities_counts=entities_counts,
            mode=mode,
        )

    vault_id = str(uuid.uuid4())
    cipher = TenantSecretCipher(EnvKeyProvider.from_env())
    encrypted = cipher.encrypt(
        json.dumps(token_map, ensure_ascii=False),
        organization_id=str(organization_id),
        record_id=vault_id,
        field_name="pii_vault",
    )
    payload_str = json.dumps(encrypted.to_dict())
    redis_key = _vault_redis_key(str(organization_id), vault_id)

    stored_in_redis = False
    client: redis.Redis | None = None
    try:
        client = _get_redis_client()
        client.setex(redis_key, PII_VAULT_TTL_SECONDS, payload_str)
        stored_in_redis = True
    except Exception:  # noqa: BLE001
        stored_in_redis = False
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()

    if not stored_in_redis:
        with _LOCAL_VAULT_LOCK:
            _LOCAL_VAULT_FALLBACK[redis_key] = (
                time.monotonic() + PII_VAULT_TTL_SECONDS,
                payload_str,
            )

    return PIIProtectionResult(
        protected_text=protected_text,
        vault_id=vault_id,
        entities_counts=entities_counts,
        mode=mode,
    )


def _replace_tokens_recursive(value: Any, token_map: dict[str, str]) -> Any:
    """Reemplaza tokens [KIND_N] por su valor original en estructuras JSON."""
    if isinstance(value, str):
        updated = value
        for token, original in token_map.items():
            updated = updated.replace(token, original)
        return updated
    if isinstance(value, list):
        return [_replace_tokens_recursive(item, token_map) for item in value]
    if isinstance(value, dict):
        return {k: _replace_tokens_recursive(v, token_map) for k, v in value.items()}
    return value


def purge_pii_vault(*, organization_id: str, vault_id: str | None) -> None:
    """Elimina inmediatamente el mapa cifrado del PII Vault."""
    if not vault_id:
        return
    redis_key = _vault_redis_key(str(organization_id), vault_id)
    with _LOCAL_VAULT_LOCK:
        _LOCAL_VAULT_FALLBACK.pop(redis_key, None)

    client: redis.Redis | None = None
    try:
        with contextlib.suppress(Exception):
            client = _get_redis_client()
            client.delete(redis_key)
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()


def rehydrate_and_purge_pii(
    data: Any,
    *,
    organization_id: str,
    vault_id: str | None,
) -> Any:
    """Descifra el mapa temporal, rehidrata la salida y purga Redis inmediatamente."""
    if not vault_id:
        return data

    redis_key = _vault_redis_key(str(organization_id), vault_id)
    raw_encrypted: str | None = None
    client: redis.Redis | None = None

    try:
        try:
            client = _get_redis_client()
            raw_encrypted = client.get(redis_key)
        except Exception:  # noqa: BLE001
            raw_encrypted = None
        finally:
            if client is not None:
                with contextlib.suppress(Exception):
                    client.close()

        if raw_encrypted is None:
            with _LOCAL_VAULT_LOCK:
                entry = _LOCAL_VAULT_FALLBACK.pop(redis_key, None)
                if entry and entry[0] >= time.monotonic():
                    raw_encrypted = entry[1]

        if not raw_encrypted:
            return data

        payload = EncryptedPayload.from_dict(json.loads(raw_encrypted))
        cipher = TenantSecretCipher(EnvKeyProvider.from_env())
        decrypted_json = cipher.decrypt(
            payload,
            organization_id=str(organization_id),
            record_id=vault_id,
            field_name="pii_vault",
        )
        token_map = json.loads(decrypted_json)
        return _replace_tokens_recursive(data, token_map)
    finally:
        purge_pii_vault(organization_id=organization_id, vault_id=vault_id)
