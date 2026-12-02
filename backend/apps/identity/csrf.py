"""Validación explícita de CSRF para endpoints basados en cookie HttpOnly."""

from django.middleware.csrf import CsrfViewMiddleware
from rest_framework.exceptions import PermissionDenied
from rest_framework.request import Request


def enforce_csrf(request: Request) -> None:
    """Aplica validación CSRF de Django sobre peticiones DRF que leen cookies de sesión."""
    django_request = getattr(request, "_request", request)
    middleware = CsrfViewMiddleware(lambda req: None)
    middleware.process_request(django_request)
    reason = middleware.process_view(django_request, lambda req: None, (), {})
    if reason is not None:
        raise PermissionDenied("Validación CSRF fallida o ausente.")
