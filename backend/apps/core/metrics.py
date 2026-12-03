"""Registro de métricas Prometheus (formato texto 0.0.4) respaldado por Redis y memoria."""

import contextlib
import threading

import redis
from django.conf import settings

_HISTOGRAM_BUCKETS: tuple[float, ...] = (0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
_REDIS_PREFIX = "nexoflow:metrics:"

_LOCAL_LOCK = threading.Lock()
_LOCAL_COUNTERS: dict[str, int] = {}
_LOCAL_FLOATS: dict[str, float] = {}


def _get_redis_client() -> redis.Redis:
    return redis.Redis.from_url(
        settings.REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=1,
        socket_timeout=1,
    )


def _incr_counter(key: str, amount: int = 1) -> None:
    if amount == 0:
        return
    with _LOCAL_LOCK:
        _LOCAL_COUNTERS[key] = _LOCAL_COUNTERS.get(key, 0) + amount
    client: redis.Redis | None = None
    try:
        with contextlib.suppress(Exception):
            client = _get_redis_client()
            client.incrby(f"{_REDIS_PREFIX}{key}", amount)
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()


def _incr_float(key: str, amount: float) -> None:
    with _LOCAL_LOCK:
        _LOCAL_FLOATS[key] = _LOCAL_FLOATS.get(key, 0.0) + amount
    client: redis.Redis | None = None
    try:
        with contextlib.suppress(Exception):
            client = _get_redis_client()
            client.incrbyfloat(f"{_REDIS_PREFIX}{key}", amount)
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()


def _read_all_metrics() -> tuple[dict[str, int], dict[str, float]]:
    counters: dict[str, int]
    floats: dict[str, float]
    with _LOCAL_LOCK:
        counters = dict(_LOCAL_COUNTERS)
        floats = dict(_LOCAL_FLOATS)

    client: redis.Redis | None = None
    try:
        with contextlib.suppress(Exception):
            client = _get_redis_client()
            keys = list(client.scan_iter(match=f"{_REDIS_PREFIX}*"))
            if keys:
                values = client.mget(keys)
                for full_key, raw_val in zip(keys, values, strict=False):
                    if raw_val is None:
                        continue
                    short_key = str(full_key).removeprefix(_REDIS_PREFIX)
                    if short_key.startswith("hist_sum:"):
                        floats[short_key] = float(raw_val)
                    else:
                        counters[short_key] = int(float(raw_val))
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()

    return counters, floats


def inc_workflow_execution(status: str) -> None:
    """Incrementa contador de ejecuciones de workflow por estado terminal."""
    clean_status = str(status or "unknown").strip().lower()
    _incr_counter(f"wf_exec:{clean_status}", 1)


def observe_node_duration(node_type: str, duration_seconds: float) -> None:
    """Registra la duración de un nodo en el histograma Prometheus."""
    clean_type = str(node_type or "unknown").strip().lower()
    val = max(0.0, float(duration_seconds))
    _incr_float(f"hist_sum:{clean_type}", val)
    _incr_counter(f"hist_count:{clean_type}", 1)
    for bucket in _HISTOGRAM_BUCKETS:
        if val <= bucket:
            _incr_counter(f"hist_bucket:{clean_type}:{bucket}", 1)
    _incr_counter(f"hist_bucket:{clean_type}:+Inf", 1)


def inc_ai_cache_hit() -> None:
    """Incrementa contador de aciertos en caché normalizada de IA."""
    _incr_counter("ai_cache_hits", 1)


def inc_ai_fallback() -> None:
    """Incrementa contador de conmutaciones de proveedor IA (fallback)."""
    _incr_counter("ai_fallback", 1)


def inc_pii_entities_masked(count: int) -> None:
    """Incrementa el total de entidades PII protegidas por el PII Vault."""
    if count > 0:
        _incr_counter("pii_masked", int(count))


def adjust_dlq_pending(delta: int) -> None:
    """Ajusta el gauge aproximado de eventos pendientes en Dead-Letter Queue."""
    with _LOCAL_LOCK:
        _LOCAL_COUNTERS["dlq_pending"] = max(0, _LOCAL_COUNTERS.get("dlq_pending", 0) + int(delta))
    client: redis.Redis | None = None
    try:
        with contextlib.suppress(Exception):
            client = _get_redis_client()
            key = f"{_REDIS_PREFIX}dlq_pending"
            new_val = client.incrby(key, int(delta))
            if new_val < 0:
                client.set(key, 0)
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()


def inc_egress_blocked() -> None:
    """Incrementa contador de peticiones salientes bloqueadas por Egress Firewall."""
    _incr_counter("egress_blocked", 1)


def inc_workflow_test_run(passed: bool) -> None:
    """Incrementa contador de ejecuciones de tests unitarios de workflows."""
    result = "passed" if passed else "failed"
    _incr_counter(f"wf_test:{result}", 1)


def render_prometheus_metrics() -> str:
    """Renderiza todas las métricas NexoFlow en formato Prometheus Text Exposition 0.0.4."""
    counters, floats = _read_all_metrics()
    lines: list[str] = [
        "# HELP nexoflow_workflow_executions_total Total de ejecuciones de workflows por estado.",
        "# TYPE nexoflow_workflow_executions_total counter",
    ]

    exec_statuses = sorted(
        {k.removeprefix("wf_exec:") for k in counters if k.startswith("wf_exec:")}
        | {"completed", "failed"}
    )
    for st in exec_statuses:
        val = counters.get(f"wf_exec:{st}", 0)
        lines.append(f'nexoflow_workflow_executions_total{{status="{st}"}} {val}')

    lines.extend(
        [
            "# HELP nexoflow_node_duration_seconds Duración de ejecución por tipo de nodo.",
            "# TYPE nexoflow_node_duration_seconds histogram",
        ]
    )
    node_types = sorted(
        {k.removeprefix("hist_count:") for k in counters if k.startswith("hist_count:")}
    )
    if not node_types:
        node_types = ["trigger"]
    for ntype in node_types:
        for bucket in _HISTOGRAM_BUCKETS:
            val = counters.get(f"hist_bucket:{ntype}:{bucket}", 0)
            lines.append(
                f'nexoflow_node_duration_seconds_bucket{{node_type="{ntype}",le="{bucket}"}} {val}'
            )
        inf_val = counters.get(f"hist_bucket:{ntype}:+Inf", 0)
        lines.append(
            f'nexoflow_node_duration_seconds_bucket{{node_type="{ntype}",le="+Inf"}} {inf_val}'
        )
        lines.append(
            f'nexoflow_node_duration_seconds_sum{{node_type="{ntype}"}} '
            f"{floats.get(f'hist_sum:{ntype}', 0.0):.6f}"
        )
        lines.append(
            f'nexoflow_node_duration_seconds_count{{node_type="{ntype}"}} '
            f"{counters.get(f'hist_count:{ntype}', 0)}"
        )

    lines.extend(
        [
            "# HELP nexoflow_ai_cache_hits_total Aciertos en caché normalizada de IA.",
            "# TYPE nexoflow_ai_cache_hits_total counter",
            f"nexoflow_ai_cache_hits_total {counters.get('ai_cache_hits', 0)}",
            "# HELP nexoflow_ai_fallback_total Conmutaciones fallback entre proveedores IA.",
            "# TYPE nexoflow_ai_fallback_total counter",
            f"nexoflow_ai_fallback_total {counters.get('ai_fallback', 0)}",
            "# HELP nexoflow_pii_entities_masked_total Entidades PII protegidas por PII Vault.",
            "# TYPE nexoflow_pii_entities_masked_total counter",
            f"nexoflow_pii_entities_masked_total {counters.get('pii_masked', 0)}",
            "# HELP nexoflow_dlq_pending_events Eventos pendientes en Dead-Letter Queue.",
            "# TYPE nexoflow_dlq_pending_events gauge",
            f"nexoflow_dlq_pending_events {max(0, counters.get('dlq_pending', 0))}",
            "# HELP nexoflow_egress_blocked_total Peticiones bloqueadas por Egress Firewall.",
            "# TYPE nexoflow_egress_blocked_total counter",
            f"nexoflow_egress_blocked_total {counters.get('egress_blocked', 0)}",
            "# HELP nexoflow_workflow_test_runs_total Ejecuciones de tests unitarios de workflows.",
            "# TYPE nexoflow_workflow_test_runs_total counter",
            (
                'nexoflow_workflow_test_runs_total{result="passed"} '
                f"{counters.get('wf_test:passed', 0)}"
            ),
            (
                'nexoflow_workflow_test_runs_total{result="failed"} '
                f"{counters.get('wf_test:failed', 0)}"
            ),
        ]
    )
    return "\n".join(lines) + "\n"
