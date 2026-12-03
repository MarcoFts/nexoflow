# ADR-003: Autenticación JWT, Cookies HttpOnly, CSRF y Renovación de Sesiones

- **Estado:** Aceptada
- **Fecha:** 2026-12-02

## Contexto
Almacenar tokens JWT en `localStorage` expone la sesión a ataques XSS, mientras que usar cookies sin protección CSRF expone los endpoints de renovación/cierre a CSRF.

## Decisión
1. `access_token` JWT de vida corta (15 minutos) mantenido exclusivamente en memoria del cliente React.
2. `refresh_token` almacenado en cookie `HttpOnly`, `Secure` (producción), `SameSite=Lax`, acotada a `Path=/api/v1/auth/`.
3. Protección CSRF obligatoria (`CsrfViewMiddleware` + `X-CSRFToken`) en endpoints que consumen cookie (`refresh`, `logout`, `logout-all`) y listas explícitas `CORS_ALLOWED_ORIGINS` / `CSRF_TRUSTED_ORIGINS`.
4. Rotación de un solo uso por `session_family_id`, TTL deslizante de 7 días y absoluto máximo de 30 días; detección de replay revoca toda la familia de sesión.

## Consecuencias
- Protección robusta combinada frente a XSS, CSRF y robo de refresh tokens.
