"""Serializadores de entrada y salida del módulo de identidad."""

from rest_framework import serializers

from apps.identity.models import User, UserSession


class RegisterSerializer(serializers.Serializer):
    """Valida datos de registro de cuenta."""

    email = serializers.EmailField()
    full_name = serializers.CharField(min_length=2, max_length=150)
    password = serializers.CharField(write_only=True, min_length=12)


class LoginSerializer(serializers.Serializer):
    """Valida credenciales de inicio de sesión."""

    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)


class VerifyEmailSerializer(serializers.Serializer):
    """Valida el token de verificación de correo."""

    token = serializers.CharField()


class PasswordResetRequestSerializer(serializers.Serializer):
    """Valida la solicitud de recuperación de contraseña."""

    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    """Valida la confirmación de nueva contraseña con token."""

    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, min_length=12)


class UserProfileSerializer(serializers.ModelSerializer):
    """Serializa el perfil del usuario autenticado sin campos sensibles."""

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "is_platform_admin",
            "is_email_verified",
            "created_at",
        ]
        read_only_fields = fields


class UserSessionSerializer(serializers.ModelSerializer):
    """Serializa una sesión activa o revocada para gestión de dispositivos."""

    is_current = serializers.SerializerMethodField()

    class Meta:
        model = UserSession
        fields = [
            "id",
            "user_agent",
            "created_at",
            "last_seen_at",
            "absolute_expires_at",
            "revoked_at",
            "is_current",
        ]
        read_only_fields = fields

    def get_is_current(self, obj: UserSession) -> bool:
        """Indica si la sesión corresponde al token Bearer actual."""
        current_session = self.context.get("current_session")
        return bool(current_session and current_session.id == obj.id)
