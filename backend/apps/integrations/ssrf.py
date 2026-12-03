"""Protección SSRF estricta y cliente HTTPS con pinning de IP resuelta."""

import http.client
import ipaddress
import json
import re
import socket
import ssl
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlparse

_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")
_METADATA_IP = ipaddress.ip_address("169.254.169.254")
_ALLOWED_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE"})
_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_BLOCKED_HOSTNAMES = frozenset({"localhost", "localhost.localdomain"})
_DOMAIN_PATTERN_RE = re.compile(
    r"^(\*\.)?[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$"
)


class SSRFBlockedError(ValueError):
    """Excepción lanzada cuando una URL o IP viola la política anti-SSRF."""


class EgressBlockedError(SSRFBlockedError):
    """Excepción lanzada cuando un dominio saliente no está en el allowlist de la organización."""


@dataclass(frozen=True)
class OutboundHttpResponse:
    """Respuesta HTTP saliente sanitizada y acotada en tamaño."""

    status_code: int
    headers: dict[str, str]
    body_text: str
    json_body: Any
    final_url: str


def _assert_public_ip(raw_ip: str) -> str:
    """Valida que una dirección IP sea pública y no pertenezca a rangos internos."""
    cleaned = raw_ip.split("%", 1)[0].strip("[]")
    try:
        ip = ipaddress.ip_address(cleaned)
    except ValueError as exc:
        raise SSRFBlockedError(f"Dirección IP inválida: {raw_ip}") from exc

    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped

    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or ip == _METADATA_IP
        or (ip.version == 4 and ip in _CGNAT_NET)
    ):
        raise SSRFBlockedError(f"Dirección IP bloqueada por política SSRF: {ip}")

    return str(ip)


def validate_url_syntax(
    url: str,
    *,
    allow_ports: frozenset[int] = frozenset({443}),
) -> tuple[str, int, str]:
    """Valida sintaxis HTTPS, ausencia de credenciales embebidas y puerto permitido."""
    if not isinstance(url, str) or not url.strip():
        raise SSRFBlockedError("La URL saliente es obligatoria.")

    parsed = urlparse(url.strip())
    if parsed.scheme.lower() != "https":
        raise SSRFBlockedError("Solo se permiten URLs con esquema https://.")
    if parsed.username or parsed.password:
        raise SSRFBlockedError("No se permiten credenciales embebidas en la URL.")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise SSRFBlockedError("La URL debe incluir un hostname válido.")
    if (
        hostname in _BLOCKED_HOSTNAMES
        or hostname.endswith(".localhost")
        or hostname.endswith(".local")
        or hostname.endswith(".internal")
    ):
        raise SSRFBlockedError(f"Hostname bloqueado por política SSRF: {hostname}")

    try:
        port = parsed.port or 443
    except ValueError as exc:
        raise SSRFBlockedError("Puerto inválido en la URL.") from exc

    if port not in allow_ports:
        raise SSRFBlockedError(f"Puerto no permitido por política SSRF: {port}")

    # Si el hostname es una IP literal, validar antes de intentar resolución DNS
    try:
        ipaddress.ip_address(hostname.strip("[]"))
    except ValueError:
        pass
    else:
        _assert_public_ip(hostname)

    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"
    return hostname, port, path


def validate_outbound_url(
    url: str,
    *,
    allow_ports: frozenset[int] = frozenset({443}),
    resolver=socket.getaddrinfo,
) -> tuple[str, str, int, str]:
    """Resuelve DNS y verifica que todas las IPs resultantes sean públicas."""
    hostname, port, path_and_query = validate_url_syntax(url, allow_ports=allow_ports)

    try:
        addr_info = resolver(hostname, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise SSRFBlockedError(f"No se pudo resolver DNS para {hostname}: {exc}") from exc

    if not addr_info:
        raise SSRFBlockedError(f"Sin direcciones DNS válidas para {hostname}.")

    resolved_ips: list[str] = []
    for entry in addr_info:
        sockaddr = entry[4]
        if not sockaddr:
            continue
        candidate_ip = str(sockaddr[0])
        resolved_ips.append(_assert_public_ip(candidate_ip))

    if not resolved_ips:
        raise SSRFBlockedError(f"No se obtuvieron direcciones IP públicas para {hostname}.")

    return hostname, resolved_ips[0], port, path_and_query


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Conexión HTTPS que conecta directamente a la IP validada preservando SNI/TLS."""

    def __init__(
        self,
        *,
        resolved_ip: str,
        hostname: str,
        port: int,
        timeout: int,
        context: ssl.SSLContext | None = None,
    ) -> None:
        tls_context = context or ssl.create_default_context()
        super().__init__(host=hostname, port=port, timeout=timeout, context=tls_context)
        self._resolved_ip = resolved_ip
        self._sni_hostname = hostname

    def connect(self) -> None:
        raw_sock = socket.create_connection((self._resolved_ip, self.port), self.timeout)
        self.sock = self._context.wrap_socket(raw_sock, server_hostname=self._sni_hostname)


def validate_domain_pattern(pattern: str) -> str:
    """Valida y normaliza un patrón de dominio permitido para Egress Firewall."""
    normalized = str(pattern or "").strip().lower().rstrip(".")
    if not normalized or not _DOMAIN_PATTERN_RE.match(normalized):
        raise ValueError(
            "Patrón de dominio inválido. Usa un FQDN válido o comodín simple (ej. *.hubapi.com)."
        )
    bare = normalized.removeprefix("*.")
    if (
        bare in _BLOCKED_HOSTNAMES
        or bare.endswith(".localhost")
        or bare.endswith(".local")
        or bare.endswith(".internal")
    ):
        raise ValueError("No se permiten dominios internos en el Egress Firewall.")
    return normalized


def match_domain_pattern(hostname: str, pattern: str) -> bool:
    """Evalúa si un hostname coincide con una regla exacta o comodín simple (*.dominio.tld)."""
    host = hostname.strip().lower().rstrip(".")
    pat = pattern.strip().lower().rstrip(".")
    if not pat:
        return False
    if pat.startswith("*."):
        suffix = pat[1:]  # incluye el punto inicial: '.hubapi.com'
        return host.endswith(suffix) and len(host) > len(suffix)
    return host == pat


def enforce_organization_egress_policy(
    *,
    organization_id: str,
    hostname: str,
    port: int,
    url: str,
) -> None:
    """Aplica el Egress Firewall opt-in de la organización y audita cualquier bloqueo."""
    from apps.audit.services import record_audit_event
    from apps.core.tenancy import tenant_transaction
    from apps.integrations.models import OrganizationEgressRule
    from apps.organizations.models import Organization

    org = Organization.objects.only("id", "settings_json").filter(id=organization_id).first()
    if org is None:
        return
    if not bool((org.settings_json or {}).get("egress_allowlist_enabled", False)):
        return

    with tenant_transaction(organization_id):
        rules = list(
            OrganizationEgressRule.objects.for_organization(organization_id).filter(is_active=True)
        )
        for rule in rules:
            ports = [int(p) for p in (rule.allowed_ports or [443])]
            if match_domain_pattern(hostname, rule.domain_pattern) and port in ports:
                return

    record_audit_event(
        "egress.blocked",
        organization=org,
        resource_type="egress",
        metadata={"hostname": hostname, "port": port, "url": url[:500]},
    )
    from apps.core.metrics import inc_egress_blocked

    inc_egress_blocked()
    raise EgressBlockedError(
        f"Dominio bloqueado por el Egress Firewall de la organización: {hostname}:{port}"
    )


def safe_https_request(
    *,
    method: str,
    url: str,
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout_seconds: int = 15,
    max_redirects: int = 3,
    max_response_bytes: int = 524288,
    resolver=socket.getaddrinfo,
    connection_factory=_PinnedHTTPSConnection,
    organization_id: str | None = None,
    egress_checker=enforce_organization_egress_policy,
) -> OutboundHttpResponse:
    """Ejecuta una petición HTTPS segura con validación SSRF y Egress por cada redirección."""
    normalized_method = method.upper().strip()
    if normalized_method not in _ALLOWED_METHODS:
        raise SSRFBlockedError(f"Método HTTP no permitido: {method}")

    current_url = url
    current_method = normalized_method
    current_body = body
    req_headers = dict(headers or {})

    for _ in range(max_redirects + 1):
        hostname, resolved_ip, port, path_and_query = validate_outbound_url(
            current_url,
            resolver=resolver,
        )
        if organization_id:
            egress_checker(
                organization_id=str(organization_id),
                hostname=hostname,
                port=port,
                url=current_url,
            )
        conn = connection_factory(
            resolved_ip=resolved_ip,
            hostname=hostname,
            port=port,
            timeout=timeout_seconds,
        )
        try:
            conn.request(current_method, path_and_query, body=current_body, headers=req_headers)
            resp = conn.getresponse()
            raw_bytes = resp.read(max_response_bytes + 1)
            resp_headers = {k.lower(): v for k, v in resp.getheaders()}
            status_code = resp.status
        finally:
            conn.close()

        if status_code in _REDIRECT_STATUSES and "location" in resp_headers:
            current_url = urljoin(current_url, resp_headers["location"])
            if status_code == 303:
                current_method = "GET"
                current_body = None
            continue

        truncated = raw_bytes[:max_response_bytes]
        body_text = truncated.decode("utf-8", errors="replace")
        json_body: Any = None
        if body_text.strip():
            try:
                json_body = json.loads(body_text)
            except ValueError:
                json_body = None

        return OutboundHttpResponse(
            status_code=status_code,
            headers=resp_headers,
            body_text=body_text,
            json_body=json_body,
            final_url=current_url,
        )

    raise SSRFBlockedError("Demasiadas redirecciones.")
