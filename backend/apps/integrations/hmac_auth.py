"""Firma y verificación HMAC-SHA256 en tiempo constante con ventana anti-replay."""

import hashlib
import hmac
import time
import uuid

HEADER_TIMESTAMP = "X-NexoFlow-Timestamp"
HEADER_DELIVERY = "X-NexoFlow-Delivery"
HEADER_SIGNATURE = "X-NexoFlow-Signature"


class WebhookSignatureError(ValueError):
    """Error lanzado cuando la firma HMAC o la ventana temporal de un webhook es inválida."""


def compute_hmac_signature(
    *,
    secret: str,
    timestamp: str,
    delivery_id: str,
    raw_body: bytes,
) -> str:
    """Calcula la firma HMAC-SHA256 con prefijo v1=<hex>."""
    prefix = f"{timestamp}.{delivery_id}.".encode()
    digest = hmac.new(secret.encode("utf-8"), prefix + raw_body, hashlib.sha256).hexdigest()
    return f"v1={digest}"


def sign_webhook_payload(
    *,
    secret: str,
    raw_body: bytes,
    timestamp: int | None = None,
    delivery_id: str | None = None,
) -> dict[str, str]:
    """Genera las cabeceras estándar de firma HMAC-SHA256 para webhooks salientes."""
    ts_str = str(int(time.time()) if timestamp is None else timestamp)
    dlv_str = delivery_id or str(uuid.uuid4())
    signature = compute_hmac_signature(
        secret=secret,
        timestamp=ts_str,
        delivery_id=dlv_str,
        raw_body=raw_body,
    )
    return {
        HEADER_TIMESTAMP: ts_str,
        HEADER_DELIVERY: dlv_str,
        HEADER_SIGNATURE: signature,
    }


def verify_webhook_signature(
    *,
    secret: str,
    raw_body: bytes,
    timestamp_header: str,
    delivery_id: str,
    signature_header: str,
    max_age_seconds: int = 300,
    now_ts: int | None = None,
) -> None:
    """Valida firma HMAC-SHA256 en tiempo constante y frescura del timestamp."""
    if not timestamp_header or not delivery_id or not signature_header:
        raise WebhookSignatureError("Faltan cabeceras obligatorias de firma webhook.")
    if len(delivery_id) > 128:
        raise WebhookSignatureError("El identificador de entrega excede la longitud permitida.")

    try:
        ts_val = int(timestamp_header.strip())
    except ValueError as exc:
        raise WebhookSignatureError("Cabecera de timestamp inválida.") from exc

    current_ts = int(time.time()) if now_ts is None else now_ts
    if abs(current_ts - ts_val) > max_age_seconds:
        raise WebhookSignatureError(
            "El timestamp del webhook expiró fuera de la ventana anti-replay."
        )

    expected = compute_hmac_signature(
        secret=secret,
        timestamp=str(ts_val),
        delivery_id=delivery_id.strip(),
        raw_body=raw_body,
    )
    if not hmac.compare_digest(expected, signature_header.strip()):
        raise WebhookSignatureError("Firma HMAC-SHA256 inválida.")
