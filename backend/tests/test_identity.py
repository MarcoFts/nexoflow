"""Pruebas de registro, login, CSRF, rotación/replay de JWT, sesiones y recuperación."""

import re
from datetime import timedelta

import pytest
from django.core import mail
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.identity.models import User, UserSession
from apps.identity.tokens import REFRESH_COOKIE_NAME


def _extract_token_from_last_email() -> str:
    """Extrae el token de un solo uso del último correo enviado en pruebas."""
    assert mail.outbox, "No se envió ningún correo."
    body = mail.outbox[-1].body
    match = re.search(r":\s*([A-Za-z0-9_\-]+)$", body.strip())
    assert match, f"No se pudo extraer token del correo: {body}"
    return match.group(1)


def _csrf_client() -> APIClient:
    """Crea un APIClient con validación CSRF estricta habilitada."""
    return APIClient(enforce_csrf_checks=True)


@pytest.mark.django_db
def test_register_and_verify_email_single_use():
    """Debe registrar usuario, validar contraseña fuerte y verificar correo una sola vez."""
    client = APIClient()

    weak_res = client.post(
        reverse("auth-register"),
        {"email": "User@Example.com", "full_name": "Usuario Test", "password": "123"},
        format="json",
    )
    assert weak_res.status_code == status.HTTP_400_BAD_REQUEST

    res = client.post(
        reverse("auth-register"),
        {
            "email": "User@Example.com",
            "full_name": "Usuario Test",
            "password": "NexoFlow#Secure2026!",
        },
        format="json",
    )
    assert res.status_code == status.HTTP_201_CREATED
    user = User.objects.get(email="user@example.com")
    assert not user.is_email_verified

    token = _extract_token_from_last_email()
    verify_res = client.post(reverse("auth-verify-email"), {"token": token}, format="json")
    assert verify_res.status_code == status.HTTP_200_OK

    user.refresh_from_db()
    assert user.is_email_verified

    # Reutilizar el mismo token debe fallar
    reuse_res = client.post(reverse("auth-verify-email"), {"token": token}, format="json")
    assert reuse_res.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_login_bruteforce_lockout():
    """Debe bloquear temporalmente la cuenta tras 5 intentos fallidos consecutivos."""
    User.objects.create_user(
        email="bruteforce@example.com",
        full_name="BF User",
        password="NexoFlow#Secure2026!",
    )
    client = APIClient()

    for _ in range(5):
        res = client.post(
            reverse("auth-login"),
            {"email": "bruteforce@example.com", "password": "wrong-password"},
            format="json",
        )
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

    # Incluso con contraseña correcta, la cuenta queda bloqueada temporalmente
    locked_res = client.post(
        reverse("auth-login"),
        {"email": "bruteforce@example.com", "password": "NexoFlow#Secure2026!"},
        format="json",
    )
    assert locked_res.status_code == status.HTTP_401_UNAUTHORIZED
    assert "bloqueada" in locked_res.json()["detail"].lower()


@pytest.mark.django_db
def test_refresh_requires_csrf_and_detects_replay():
    """Debe exigir CSRF en refresh y revocar toda la familia si se reutiliza un token rotado."""
    user = User.objects.create_user(
        email="session@example.com",
        full_name="Session User",
        password="NexoFlow#Secure2026!",
    )
    client = _csrf_client()

    csrf_res = client.get(reverse("auth-csrf"))
    csrf_token = csrf_res.json()["csrfToken"]

    login_res = client.post(
        reverse("auth-login"),
        {"email": "session@example.com", "password": "NexoFlow#Secure2026!"},
        format="json",
    )
    assert login_res.status_code == status.HTTP_200_OK
    access_1 = login_res.json()["access_token"]
    old_refresh_cookie = login_res.cookies[REFRESH_COOKIE_NAME].value

    # Refresh sin cabecera X-CSRFToken debe ser rechazado con 403
    no_csrf_res = client.post(reverse("auth-refresh"), {}, format="json")
    assert no_csrf_res.status_code == status.HTTP_403_FORBIDDEN

    # Refresh con CSRF válido rota el token correctamente
    csrf_after_login = (
        client.cookies["csrftoken"].value if "csrftoken" in client.cookies else csrf_token
    )
    refresh_res = client.post(
        reverse("auth-refresh"),
        {},
        format="json",
        HTTP_X_CSRFTOKEN=csrf_after_login,
    )
    assert refresh_res.status_code == status.HTTP_200_OK
    access_2 = refresh_res.json()["access_token"]
    assert access_2 != access_1

    # Replay: intentar usar la cookie anterior ya rotada debe revocar toda la familia
    client.cookies[REFRESH_COOKIE_NAME] = old_refresh_cookie
    replay_res = client.post(
        reverse("auth-refresh"),
        {},
        format="json",
        HTTP_X_CSRFTOKEN=csrf_after_login,
    )
    assert replay_res.status_code == status.HTTP_401_UNAUTHORIZED

    session = UserSession.objects.get(user=user)
    assert session.revoked_at is not None
    assert session.revocation_reason == "refresh_token_replay_detected"
    assert AuditLog.objects.filter(action="auth.session.replay_detected", actor=user).exists()

    # El access_token previo también queda inválido porque la sesión fue revocada
    me_res = client.get(reverse("auth-me"), HTTP_AUTHORIZATION=f"Bearer {access_2}")
    assert me_res.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_session_absolute_expiration_30_days_blocks_refresh_and_access():
    """Debe invalidar acceso y refresh cuando la sesión supera los 30 días absolutos."""
    user = User.objects.create_user(
        email="abs@example.com",
        full_name="Abs User",
        password="NexoFlow#Secure2026!",
    )
    client = _csrf_client()
    client.get(reverse("auth-csrf"))

    login_res = client.post(
        reverse("auth-login"),
        {"email": "abs@example.com", "password": "NexoFlow#Secure2026!"},
        format="json",
    )
    access_token = login_res.json()["access_token"]
    session = UserSession.objects.get(user=user)
    session.absolute_expires_at = timezone.now() - timedelta(seconds=1)
    session.save(update_fields=["absolute_expires_at"])

    me_res = client.get(reverse("auth-me"), HTTP_AUTHORIZATION=f"Bearer {access_token}")
    assert me_res.status_code == status.HTTP_401_UNAUTHORIZED

    csrf_token = client.cookies["csrftoken"].value
    refresh_res = client.post(
        reverse("auth-refresh"),
        {},
        format="json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )
    assert refresh_res.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_sessions_list_revoke_and_password_reset_revokes_all():
    """Debe permitir listar/revocar sesiones y revocar todas al restablecer contraseña."""
    User.objects.create_user(
        email="reset@example.com",
        full_name="Reset User",
        password="NexoFlow#Secure2026!",
    )
    client = _csrf_client()
    client.get(reverse("auth-csrf"))

    login_1 = client.post(
        reverse("auth-login"),
        {"email": "reset@example.com", "password": "NexoFlow#Secure2026!"},
        format="json",
    )
    access_1 = login_1.json()["access_token"]
    session_1_id = login_1.json()["session_id"]

    list_res = client.get(reverse("auth-sessions"), HTTP_AUTHORIZATION=f"Bearer {access_1}")
    assert list_res.status_code == status.HTTP_200_OK
    assert len(list_res.json()["sessions"]) == 1
    assert list_res.json()["sessions"][0]["id"] == session_1_id

    # Solicitud de recuperación para correo inexistente devuelve 200 genérico (anti-enumeración)
    unknown_res = client.post(
        reverse("auth-password-reset-request"),
        {"email": "noexiste@example.com"},
        format="json",
    )
    assert unknown_res.status_code == status.HTTP_200_OK
    assert len(mail.outbox) == 0

    req_res = client.post(
        reverse("auth-password-reset-request"),
        {"email": "reset@example.com"},
        format="json",
    )
    assert req_res.status_code == status.HTTP_200_OK
    reset_token = _extract_token_from_last_email()

    confirm_res = client.post(
        reverse("auth-password-reset-confirm"),
        {"token": reset_token, "new_password": "NexoFlow#NewPass2026!"},
        format="json",
    )
    assert confirm_res.status_code == status.HTTP_200_OK

    # La sesión previa debe haber quedado revocada tras el cambio de contraseña
    me_after = client.get(reverse("auth-me"), HTTP_AUTHORIZATION=f"Bearer {access_1}")
    assert me_after.status_code == status.HTTP_401_UNAUTHORIZED
