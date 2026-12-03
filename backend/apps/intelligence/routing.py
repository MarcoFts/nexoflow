"""Circuit Breaker y caché por hash normalizado en Redis para la capa de IA."""

import contextlib
import hashlib
import json
import threading
import time
import unicodedata
from typing import Any

import redis
from django.conf import settings

CB_FAILURE_THRESHOLD = 3
CB_FAILURE_WINDOW_SECONDS = 60
CB_OPEN_TTL_SECONDS = 120

_LOCAL_LOCK = threading.Lock()
_LOCAL_CB_FAILS: dict[str, list[float]] = {}
_LOCAL_CB_OPEN: dict[str, float] = {}
_LOCAL_CACHE: dict[str, tuple[float, str]] = {}


def _get_redis_client() -> redis.Redis:
    """Crea un cliente Redis de corta latencia para routing y caché IA."""
    return redis.Redis.from_url(
        settings.REDIS_URL,
        socket_connect_timeout=1.5,
        socket_timeout=1.5,
        decode_responses=True,
    )


def _cb_open_key(provider_id: str) -> str:
    return f"nexoflow:cb:ai:{provider_id}:open"


def _cb_fail_key(provider_id: str) -> str:
    return f"nexoflow:cb:ai:{provider_id}:fails"


def is_circuit_open(provider_id: str | None) -> bool:
    """Indica si el circuito del proveedor IA está abierto por fallos recientes."""
    if not provider_id:
        return False
    pid = str(provider_id)
    open_key = _cb_open_key(pid)
    client: redis.Redis | None = None
    try:
        client = _get_redis_client()
        return bool(client.exists(open_key))
    except Exception:  # noqa: BLE001
        with _LOCAL_LOCK:
            until = _LOCAL_CB_OPEN.get(pid, 0.0)
            if until > time.monotonic():
                return True
            _LOCAL_CB_OPEN.pop(pid, None)
            return False
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()


def record_provider_failure(provider_id: str | None) -> None:
    """Incrementa contador de fallos y abre el circuito al alcanzar el umbral."""
    if not provider_id:
        return
    pid = str(provider_id)
    fail_key = _cb_fail_key(pid)
    open_key = _cb_open_key(pid)
    client: redis.Redis | None = None
    try:
        client = _get_redis_client()
        count = int(client.incr(fail_key))
        if count == 1:
            client.expire(fail_key, CB_FAILURE_WINDOW_SECONDS)
        if count >= CB_FAILURE_THRESHOLD:
            client.setex(open_key, CB_OPEN_TTL_SECONDS, "1")
            client.delete(fail_key)
    except Exception:  # noqa: BLE001
        now = time.monotonic()
        with _LOCAL_LOCK:
            recent = [
                t for t in _LOCAL_CB_FAILS.get(pid, []) if now - t <= CB_FAILURE_WINDOW_SECONDS
            ]
            recent.append(now)
            if len(recent) >= CB_FAILURE_THRESHOLD:
                _LOCAL_CB_OPEN[pid] = now + CB_OPEN_TTL_SECONDS
                _LOCAL_CB_FAILS.pop(pid, None)
            else:
                _LOCAL_CB_FAILS[pid] = recent
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()


def record_provider_success(provider_id: str | None) -> None:
    """Restablece el estado del circuito tras una respuesta válida del proveedor."""
    if not provider_id:
        return
    pid = str(provider_id)
    client: redis.Redis | None = None
    try:
        client = _get_redis_client()
        client.delete(_cb_fail_key(pid), _cb_open_key(pid))
    except Exception:  # noqa: BLE001
        with _LOCAL_LOCK:
            _LOCAL_CB_FAILS.pop(pid, None)
            _LOCAL_CB_OPEN.pop(pid, None)
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()


def normalize_text_for_cache(text: str) -> str:
    """Normaliza Unicode NFC y colapsa espacios para maximizar aciertos de caché."""
    normalized = unicodedata.normalize("NFC", text or "")
    return " ".join(normalized.strip().split())


def compute_ai_cache_key(
    *,
    organization_id: str,
    task_type: str,
    prompt_key: str,
    prompt_version: int,
    output_schema_name: str,
    normalized_text: str,
) -> str:
    """Calcula la clave Redis SHA-256 aislada por organización y contrato de prompt."""
    material = json.dumps(
        [
            str(organization_id),
            task_type,
            prompt_key,
            prompt_version,
            output_schema_name,
            normalized_text,
        ],
        ensure_ascii=False,
    )
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()
    return f"nexoflow:aicache:{organization_id}:{digest}"


def get_cached_ai_output(cache_key: str) -> dict[str, Any] | None:
    """Obtiene una respuesta IA cacheada si existe y es JSON válido."""
    raw: str | None = None
    client: redis.Redis | None = None
    try:
        client = _get_redis_client()
        raw = client.get(cache_key)
    except Exception:  # noqa: BLE001
        with _LOCAL_LOCK:
            entry = _LOCAL_CACHE.get(cache_key)
            if entry and entry[0] >= time.monotonic():
                raw = entry[1]
            else:
                _LOCAL_CACHE.pop(cache_key, None)
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()

    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except ValueError:
        return None


def set_cached_ai_output(cache_key: str, data: dict[str, Any], ttl_seconds: int = 3600) -> None:
    """Almacena en caché una respuesta estructurada validada (ya tokenizada si aplica)."""
    serialized = json.dumps(data, ensure_ascii=False)
    ttl = max(30, min(int(ttl_seconds), 86400))
    client: redis.Redis | None = None
    try:
        client = _get_redis_client()
        client.setex(cache_key, ttl, serialized)
    except Exception:  # noqa: BLE001
        with _LOCAL_LOCK:
            _LOCAL_CACHE[cache_key] = (time.monotonic() + ttl, serialized)
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()
