---
name: nexoflow-security
description: >-
  Controles de ciberseguridad basados en OWASP ASVS para NexoFlow: autenticación JWT+CSRF,
  protección SSRF, cifrado AES-256-GCM con rotación de claves, sanitización de logs y
  manejo seguro de webhooks. Usar al implementar o revisar seguridad en cualquier módulo.
---

# Seguridad OWASP ASVS en NexoFlow

## Sesiones, JWT y CSRF
- `access_token` JWT (15 min) solo en memoria del cliente; `refresh_token` en cookie `HttpOnly`, `Secure` (prod), `SameSite=Lax`, `Path=/api/v1/auth/`.
- Endpoints con cookie (`refresh`, `logout`, `logout-all`) requieren validación CSRF (`X-CSRFToken` + `csrftoken`).
- Rotación de un solo uso por `session_family_id` con expiración deslizante (7 días) y absoluta (30 días); ante replay, revocar toda la familia y auditar.

## Cifrado y gestión de claves (`apps/core/crypto.py`)
- Usar `AES-256-GCM` con nonce aleatorio de 96 bits y AAD `f"{organization_id}:{record_id}:{field_name}"`.
- Almacenar `{ key_id, algorithm, nonce, ciphertext }` para permitir rotación sin downtime mediante `EnvKeyProvider` / KMS.

## Protección SSRF y Webhooks
- En peticiones HTTP salientes: resolver DNS, bloquear IPs privadas/loopback/link-local/metadata (`127.0.0.0/8`, `10.0.0.0/8`, `169.254.169.254`, etc.), exigir `https://` y revalidar tras redirecciones.
- Webhooks entrantes deben validar firma HMAC-SHA256 con comparación en tiempo constante y ventana anti-replay.

## Logging seguro
- Toda salida de log pasa por `SensitiveDataFilter` para redactar contraseñas, tokens, cabeceras `Authorization` y claves API.
