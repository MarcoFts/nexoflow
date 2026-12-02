# API de Identidad, Organizaciones y RBAC (Fase 2)

Todos los endpoints están versionados bajo `/api/v1/`.

## 1. Flujo de Autenticación (JWT + Cookie HttpOnly + CSRF)

- **`access_token` (JWT, TTL 15 min):** se devuelve en el cuerpo JSON de `/login/` y `/refresh/` y se envía por `Authorization: Bearer <token>`. Nunca debe almacenarse en `localStorage`.
- **`refresh_token` (JWT, TTL 7 días):** se entrega exclusivamente en la cookie `HttpOnly`, `SameSite=Lax`, `Path=/api/v1/auth/` (`Secure=True` cuando `DEBUG=False`).
- **Expiración absoluta de sesión:** 30 días desde el login inicial (`UserSession.absolute_expires_at`).
- **Protección CSRF:** los endpoints `POST /refresh/`, `POST /logout/` y `POST /logout-all/` validan obligatoriamente `csrftoken` + cabecera `X-CSRFToken` (inicializable con `GET /api/v1/auth/csrf/`).
- **Detección de replay:** cada `refresh` rota el `jti` de un solo uso; si se reutiliza un token ya rotado, se revoca toda la familia de sesión y se registra `auth.session.replay_detected` en `AuditLog`.

### Endpoints de Identidad (`/api/v1/auth/`)

| Método | Ruta | Autenticación | Descripción |
|---|---|---|---|
| `GET` | `/api/v1/auth/csrf/` | Pública | Inicializa cookie y retorna `csrfToken` |
| `POST` | `/api/v1/auth/register/` | Pública (rate-limited) | Registra usuario y envía token de verificación |
| `POST` | `/api/v1/auth/verify-email/` | Pública | Verifica correo con token de un solo uso |
| `POST` | `/api/v1/auth/login/` | Pública (rate-limited) | Inicia sesión (bloqueo 15 min tras 5 fallos) |
| `POST` | `/api/v1/auth/refresh/` | Cookie + CSRF | Rota refresh token y emite nuevo `access_token` |
| `POST` | `/api/v1/auth/logout/` | Cookie + CSRF | Revoca la sesión actual y borra la cookie |
| `POST` | `/api/v1/auth/logout-all/` | Bearer + CSRF | Revoca todas las sesiones del usuario |
| `GET` | `/api/v1/auth/me/` | Bearer | Perfil y organizaciones activas del usuario |
| `GET` | `/api/v1/auth/sessions/` | Bearer | Lista sesiones activas y recientes |
| `DELETE` | `/api/v1/auth/sessions/<uuid>/` | Bearer | Revoca una sesión específica |
| `POST` | `/api/v1/auth/password-reset/request/` | Pública (rate-limited) | Solicita recuperación sin enumeración de cuentas |
| `POST` | `/api/v1/auth/password-reset/confirm/` | Pública | Cambia contraseña y revoca todas las sesiones |

## 2. Organizaciones, Aislamiento y RBAC (`/api/v1/organizations/`)

### Roles oficiales (6 roles)
1. **Platform Admin** (`is_platform_admin=True`): administración transversal.
2. **Organization Owner** (`owner`): control total de la organización y asignación de otros `owner`.
3. **Organization Admin** (`admin`): gestión operativa, miembros (excepto `owner`) y auditoría.
4. **Workflow Developer** (`developer`): lectura/escritura/ejecución de workflows e integraciones.
5. **Operator** (`operator`): ejecución de workflows y decisión de aprobaciones.
6. **Viewer** (`viewer`): solo lectura de organización y workflows.

### Endpoints de Organizaciones
- `GET / POST /api/v1/organizations/`
- `GET / PATCH /api/v1/organizations/<uuid:org_id>/`
- `GET / POST /api/v1/organizations/<uuid:org_id>/members/`
- `PATCH / DELETE /api/v1/organizations/<uuid:org_id>/members/<uuid:member_id>/`
- `GET /api/v1/organizations/<uuid:org_id>/audit-logs/` (ejecutado dentro de `tenant_transaction(org_id)` con RLS activo).
