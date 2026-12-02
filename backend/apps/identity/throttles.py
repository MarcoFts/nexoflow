"""Limitadores de tasa (rate limiting) para endpoints críticos de autenticación."""

from rest_framework.throttling import AnonRateThrottle


class LoginRateThrottle(AnonRateThrottle):
    """Limita intentos de inicio de sesión por dirección IP."""

    scope = "auth_login"


class RegisterRateThrottle(AnonRateThrottle):
    """Limita registros de cuentas nuevas por dirección IP."""

    scope = "auth_register"


class PasswordResetRateThrottle(AnonRateThrottle):
    """Limita solicitudes de recuperación de contraseña por dirección IP."""

    scope = "auth_password_reset"
