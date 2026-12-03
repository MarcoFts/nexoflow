"""Vistas API para autenticación JWT+cookie, CSRF, sesiones y cuentas."""

from django.conf import settings
from django.middleware.csrf import get_token
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.identity.csrf import enforce_csrf
from apps.identity.mfa import (
    confirm_totp_device,
    delete_mfa_device,
    enroll_totp_device,
    issue_webauthn_challenge,
    register_webauthn_device,
)
from apps.identity.models import MFARecoveryCode, UserMFADevice
from apps.identity.serializers import (
    LoginSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
    UserProfileSerializer,
    UserSessionSerializer,
    VerifyEmailSerializer,
)
from apps.identity.services import (
    confirm_password_reset,
    login_user,
    logout_session,
    perform_step_up_verification,
    refresh_session,
    register_user,
    request_password_reset,
    revoke_all_user_sessions,
    revoke_session_by_id,
    verify_email_token,
    verify_mfa_login_challenge,
)
from apps.identity.sso import complete_oidc_callback, start_oidc_login
from apps.identity.throttles import (
    LoginRateThrottle,
    PasswordResetRateThrottle,
    RegisterRateThrottle,
)
from apps.identity.tokens import REFRESH_COOKIE_NAME, REFRESH_COOKIE_PATH, REFRESH_TOKEN_TTL
from apps.organizations.models import Membership


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    """Adjunta la cookie HttpOnly del refresh token con atributos seguros."""
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=int(REFRESH_TOKEN_TTL.total_seconds()),
        httponly=True,
        secure=not settings.DEBUG,
        samesite="Lax",
        path=REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response) -> None:
    """Elimina la cookie de refresh token del navegador."""
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path=REFRESH_COOKIE_PATH, samesite="Lax")


class CsrfInitView(APIView):
    """Inicializa y devuelve el token CSRF para clientes SPA."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(summary="Inicializar token CSRF", tags=["Auth"])
    def get(self, request: Request) -> Response:
        """Fuerza emisión de cookie csrftoken y retorna su valor."""
        token = get_token(request)
        return Response({"csrfToken": token}, status=status.HTTP_200_OK)


class RegisterView(APIView):
    """Registro de nuevos usuarios."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [RegisterRateThrottle]

    @extend_schema(request=RegisterSerializer, summary="Registrar cuenta", tags=["Auth"])
    def post(self, request: Request) -> Response:
        """Crea un usuario nuevo y envía verificación de correo."""
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, _ = register_user(**serializer.validated_data)
        return Response(
            {
                "user": UserProfileSerializer(user).data,
                "detail": "Cuenta creada. Revisa tu correo para verificar la dirección.",
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    """Inicio de sesión con emisión de access token y cookie HttpOnly refresh."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LoginRateThrottle]

    def get_authenticate_header(self, request: Request) -> str:
        """Devuelve esquema Bearer para que AuthenticationFailed responda 401."""
        return "Bearer"

    @extend_schema(request=LoginSerializer, summary="Iniciar sesión", tags=["Auth"])
    def post(self, request: Request) -> Response:
        """Autentica al usuario y crea una sesión rotativa o emite challenge MFA."""
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = login_user(
            email=serializer.validated_data["email"],
            password=serializer.validated_data["password"],
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
            ip_address=request.META.get("REMOTE_ADDR", ""),
        )
        # Asegura cookie CSRF lista tras iniciar sesión
        get_token(request)
        if result["mfa_required"]:
            return Response(
                {
                    "mfa_required": True,
                    "mfa_challenge_token": result["mfa_challenge_token"],
                    "methods": result["methods"],
                },
                status=status.HTTP_200_OK,
            )

        response = Response(
            {
                "mfa_required": False,
                "access_token": result["access_token"],
                "session_id": str(result["session"].id),
                "user": UserProfileSerializer(result["user"]).data,
            },
            status=status.HTTP_200_OK,
        )
        _set_refresh_cookie(response, result["refresh_token"])
        return response


class RefreshTokenView(APIView):
    """Renueva el par de tokens rotando la cookie HttpOnly (con CSRF obligatorio)."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get_authenticate_header(self, request: Request) -> str:
        """Devuelve esquema Bearer para que AuthenticationFailed responda 401."""
        return "Bearer"

    @extend_schema(
        summary="Renovar access token",
        responses={200: OpenApiResponse(description="Par de tokens renovado.")},
        tags=["Auth"],
    )
    def post(self, request: Request) -> Response:
        """Valida CSRF, rota el refresh token y emite un nuevo access token."""
        enforce_csrf(request)
        raw_refresh = request.COOKIES.get(REFRESH_COOKIE_NAME, "")
        try:
            session, new_access, new_refresh = refresh_session(raw_refresh_token=raw_refresh)
        except Exception:
            # Limpia cookie si el token fue rechazado o revocado por replay
            raise
        response = Response(
            {"access_token": new_access, "session_id": str(session.id)},
            status=status.HTTP_200_OK,
        )
        _set_refresh_cookie(response, new_refresh)
        return response


class LogoutView(APIView):
    """Cierra la sesión actual (requiere CSRF válido)."""

    permission_classes = [AllowAny]

    @extend_schema(summary="Cerrar sesión actual", tags=["Auth"])
    def post(self, request: Request) -> Response:
        """Revoca la sesión actual y elimina la cookie refresh."""
        enforce_csrf(request)
        raw_refresh = request.COOKIES.get(REFRESH_COOKIE_NAME)
        current_session = getattr(request, "current_session", None)
        logout_session(raw_refresh_token=raw_refresh, current_session=current_session)
        response = Response({"detail": "Sesión cerrada correctamente."}, status=status.HTTP_200_OK)
        _clear_refresh_cookie(response)
        return response


class LogoutAllView(APIView):
    """Revoca todas las sesiones activas del usuario autenticado (CSRF + Bearer)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Cerrar todas las sesiones", tags=["Auth"])
    def post(self, request: Request) -> Response:
        """Cierra todas las sesiones del usuario y borra la cookie local."""
        enforce_csrf(request)
        revoked_count = revoke_all_user_sessions(user=request.user, reason="user_logout_all")
        response = Response(
            {"revoked_sessions": revoked_count},
            status=status.HTTP_200_OK,
        )
        _clear_refresh_cookie(response)
        return response


class MeView(APIView):
    """Devuelve el perfil del usuario autenticado y sus organizaciones activas."""

    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Perfil y membresías del usuario actual", tags=["Auth"])
    def get(self, request: Request) -> Response:
        """Retorna perfil básico y listado de membresías activas."""
        memberships = (
            Membership.objects.select_related("organization")
            .filter(user=request.user, is_active=True, organization__is_active=True)
            .order_by("organization__name")
        )
        org_list = [
            {
                "organization_id": str(m.organization_id),
                "name": m.organization.name,
                "slug": m.organization.slug,
                "role": m.role,
            }
            for m in memberships
        ]
        return Response(
            {
                "user": UserProfileSerializer(request.user).data,
                "organizations": org_list,
            },
            status=status.HTTP_200_OK,
        )


class SessionListView(APIView):
    """Lista las sesiones del usuario autenticado."""

    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Listar sesiones del usuario", tags=["Auth"])
    def get(self, request: Request) -> Response:
        """Lista sesiones activas y recientes del usuario actual."""
        sessions = request.user.sessions.all()[:20]
        serializer = UserSessionSerializer(
            sessions,
            many=True,
            context={"current_session": getattr(request, "current_session", None)},
        )
        return Response({"sessions": serializer.data}, status=status.HTTP_200_OK)


class SessionDetailView(APIView):
    """Revoca una sesión específica del usuario autenticado."""

    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Revocar una sesión específica", tags=["Auth"])
    def delete(self, request: Request, session_id) -> Response:
        """Revoca la sesión indicada si pertenece al usuario autenticado."""
        revoke_session_by_id(user=request.user, session_id=session_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class VerifyEmailView(APIView):
    """Confirma la dirección de correo electrónico mediante token de un solo uso."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(request=VerifyEmailSerializer, summary="Verificar correo", tags=["Auth"])
    def post(self, request: Request) -> Response:
        """Valida el token y marca el correo como verificado."""
        serializer = VerifyEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        verify_email_token(raw_token=serializer.validated_data["token"])
        return Response({"detail": "Correo verificado correctamente."}, status=status.HTTP_200_OK)


class PasswordResetRequestView(APIView):
    """Solicita recuperación de contraseña sin exponer existencia de cuentas."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [PasswordResetRateThrottle]

    @extend_schema(
        request=PasswordResetRequestSerializer,
        summary="Solicitar recuperación de contraseña",
        tags=["Auth"],
    )
    def post(self, request: Request) -> Response:
        """Envía correo de recuperación si la cuenta existe, con respuesta genérica."""
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        request_password_reset(email=serializer.validated_data["email"])
        return Response(
            {"detail": "Si el correo existe, recibirás instrucciones de recuperación."},
            status=status.HTTP_200_OK,
        )


class PasswordResetConfirmView(APIView):
    """Confirma cambio de contraseña mediante token y revoca sesiones."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        request=PasswordResetConfirmSerializer,
        summary="Confirmar nueva contraseña",
        tags=["Auth"],
    )
    def post(self, request: Request) -> Response:
        """Restablece la contraseña y revoca todas las sesiones activas."""
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        confirm_password_reset(
            raw_token=serializer.validated_data["token"],
            new_password=serializer.validated_data["new_password"],
        )
        return Response(
            {"detail": "Contraseña actualizada y sesiones cerradas."},
            status=status.HTTP_200_OK,
        )


class MFADeviceListView(APIView):
    """Lista los dispositivos MFA del usuario autenticado y conteo de códigos de respaldo."""

    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Listar dispositivos MFA del usuario", tags=["MFA"])
    def get(self, request: Request) -> Response:
        devices = UserMFADevice.objects.filter(user=request.user).order_by("-created_at")
        remaining_codes = MFARecoveryCode.objects.filter(
            user=request.user, used_at__isnull=True
        ).count()
        return Response(
            {
                "devices": [
                    {
                        "id": str(d.id),
                        "name": d.name,
                        "device_type": d.device_type,
                        "is_verified": d.is_verified,
                        "last_used_at": d.last_used_at,
                        "created_at": d.created_at,
                    }
                    for d in devices
                ],
                "remaining_recovery_codes": remaining_codes,
            },
            status=status.HTTP_200_OK,
        )


class MFADeviceDetailView(APIView):
    """Elimina un dispositivo MFA del usuario."""

    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Eliminar dispositivo MFA", tags=["MFA"])
    def delete(self, request: Request, device_id) -> Response:
        delete_mfa_device(user=request.user, device_id=device_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MFATOTPEnrollView(APIView):
    """Inicia enrolamiento de un dispositivo TOTP (Authenticator)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Iniciar enrolamiento TOTP", tags=["MFA"])
    def post(self, request: Request) -> Response:
        name = str(request.data.get("name", "Authenticator"))
        device, secret, otpauth_uri = enroll_totp_device(user=request.user, name=name)
        return Response(
            {
                "device_id": str(device.id),
                "name": device.name,
                "secret": secret,
                "otpauth_uri": otpauth_uri,
            },
            status=status.HTTP_201_CREATED,
        )


class MFATOTPConfirmView(APIView):
    """Confirma el dispositivo TOTP con el primer código válido y entrega recovery codes."""

    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Confirmar dispositivo TOTP", tags=["MFA"])
    def post(self, request: Request) -> Response:
        device_id = request.data.get("device_id")
        code = str(request.data.get("code", ""))
        device, recovery_codes = confirm_totp_device(
            user=request.user,
            device_id=device_id,
            code=code,
        )
        return Response(
            {
                "device": {
                    "id": str(device.id),
                    "name": device.name,
                    "device_type": device.device_type,
                    "is_verified": device.is_verified,
                },
                "recovery_codes": recovery_codes,
            },
            status=status.HTTP_200_OK,
        )


class MFAWebAuthnRegisterOptionsView(APIView):
    """Genera opciones y challenge criptográfico para registrar una Passkey WebAuthn."""

    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Opciones de registro WebAuthn", tags=["MFA"])
    def post(self, request: Request) -> Response:
        challenge = issue_webauthn_challenge(user_id=str(request.user.id), purpose="register")
        return Response(
            {
                "challenge": challenge,
                "rp": {"name": "NexoFlow"},
                "user": {"id": str(request.user.id), "email": request.user.email},
            },
            status=status.HTTP_200_OK,
        )


class MFAWebAuthnRegisterVerifyView(APIView):
    """Registra una Passkey WebAuthn verificando el challenge emitido."""

    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Confirmar registro WebAuthn", tags=["MFA"])
    def post(self, request: Request) -> Response:
        device, recovery_codes = register_webauthn_device(
            user=request.user,
            name=str(request.data.get("name", "Passkey")),
            challenge=str(request.data.get("challenge", "")),
            credential_id=str(request.data.get("credential_id", "")),
            public_key_pem=str(request.data.get("public_key_pem", "")),
            sign_count=int(request.data.get("sign_count", 0) or 0),
        )
        return Response(
            {
                "device": {
                    "id": str(device.id),
                    "name": device.name,
                    "device_type": device.device_type,
                    "credential_id": device.credential_id,
                    "is_verified": device.is_verified,
                },
                "recovery_codes": recovery_codes,
            },
            status=status.HTTP_201_CREATED,
        )


class MFAWebAuthnAuthOptionsView(APIView):
    """Emite un challenge WebAuthn para autenticación (login 2FA o step-up)."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(summary="Opciones de autenticación WebAuthn", tags=["MFA"])
    def post(self, request: Request) -> Response:
        from apps.identity.tokens import decode_token

        user_id = str(request.data.get("user_id", "")).strip()
        challenge_token = str(request.data.get("mfa_challenge_token", "")).strip()
        if challenge_token:
            payload = decode_token(challenge_token, expected_type="mfa_challenge")
            user_id = str(payload["sub"])
        if not user_id:
            return Response(
                {"detail": "Se requiere mfa_challenge_token o user_id."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        challenge = issue_webauthn_challenge(user_id=user_id, purpose="auth")
        cred_ids = list(
            UserMFADevice.objects.filter(
                user_id=user_id, device_type="webauthn", is_verified=True
            ).values_list("credential_id", flat=True)
        )
        return Response(
            {"challenge": challenge, "allow_credentials": cred_ids},
            status=status.HTTP_200_OK,
        )


class MFAVerifyLoginView(APIView):
    """Completa la fase 2 del login verificando TOTP, código de respaldo o Passkey."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LoginRateThrottle]

    @extend_schema(summary="Verificar segundo factor MFA en login", tags=["MFA"])
    def post(self, request: Request) -> Response:
        user, session, access_token, refresh_token = verify_mfa_login_challenge(
            mfa_challenge_token=str(request.data.get("mfa_challenge_token", "")),
            code=str(request.data.get("code", "")),
            recovery_code=str(request.data.get("recovery_code", "")),
            webauthn_assertion=request.data.get("webauthn_assertion"),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
            ip_address=request.META.get("REMOTE_ADDR", ""),
        )
        get_token(request)
        response = Response(
            {
                "access_token": access_token,
                "session_id": str(session.id),
                "user": UserProfileSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )
        _set_refresh_cookie(response, refresh_token)
        return response


class MFAStepUpView(APIView):
    """Re-verifica MFA en la sesión activa para habilitar Step-Up Auth por 5 minutos."""

    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Elevar sesión con Step-Up Auth MFA", tags=["MFA"])
    def post(self, request: Request) -> Response:
        current_session = getattr(request, "current_session", None)
        if current_session is None:
            return Response(
                {"detail": "Se requiere una sesión JWT activa para Step-Up Auth."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        access_token, verified_ts = perform_step_up_verification(
            user=request.user,
            session=current_session,
            code=str(request.data.get("code", "")),
            recovery_code=str(request.data.get("recovery_code", "")),
            webauthn_assertion=request.data.get("webauthn_assertion"),
        )
        return Response(
            {"access_token": access_token, "mfa_verified_at": verified_ts},
            status=status.HTTP_200_OK,
        )


class SSOLoginStartView(APIView):
    """Inicia flujo SSO OIDC (Authorization Code + PKCE S256)."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(summary="Iniciar flujo SSO OIDC", tags=["SSO"])
    def post(self, request: Request) -> Response:
        data = start_oidc_login(
            organization_id=request.data.get("organization_id"),
            organization_slug=request.data.get("organization_slug"),
            provider_id=request.data.get("provider_id"),
            redirect_uri=str(request.data.get("redirect_uri", "")),
        )
        return Response(data, status=status.HTTP_200_OK)


class SSOLoginCallbackView(APIView):
    """Completa flujo SSO OIDC validando PKCE, JWKS y aprovisionando JIT."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(summary="Callback SSO OIDC", tags=["SSO"])
    def post(self, request: Request) -> Response:
        user, session, access_token, refresh_token, org = complete_oidc_callback(
            state=str(request.data.get("state", "")),
            code=str(request.data.get("code", "")),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
            ip_address=request.META.get("REMOTE_ADDR", ""),
        )
        get_token(request)
        response = Response(
            {
                "access_token": access_token,
                "session_id": str(session.id),
                "organization_id": str(org.id),
                "user": UserProfileSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )
        _set_refresh_cookie(response, refresh_token)
        return response
