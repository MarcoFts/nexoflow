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
    refresh_session,
    register_user,
    request_password_reset,
    revoke_all_user_sessions,
    revoke_session_by_id,
    verify_email_token,
)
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
        """Autentica al usuario y crea una sesión rotativa."""
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, session, access_token, refresh_token = login_user(
            email=serializer.validated_data["email"],
            password=serializer.validated_data["password"],
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
            ip_address=request.META.get("REMOTE_ADDR", ""),
        )
        # Asegura cookie CSRF lista tras iniciar sesión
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
