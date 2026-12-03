"""Modelos de usuarios, sesiones activas, rotación de refresh tokens y verificación."""

import uuid

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.utils import timezone

from apps.core.models import OrganizationScopedModel, TimestampedModel
from apps.organizations.rbac import OrganizationRole


class UserManager(BaseUserManager):
    """Manager personalizado que utiliza el correo electrónico como identificador único."""

    use_in_migrations = True

    def _create_user(self, email: str, password: str | None, **extra_fields):
        if not email:
            raise ValueError("El correo electrónico es obligatorio.")
        normalized_email = self.normalize_email(email).strip().lower()
        user = self.model(email=normalized_email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        """Crea un usuario estándar sin privilegios administrativos."""
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        extra_fields.setdefault("is_platform_admin", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email: str, password: str, **extra_fields):
        """Crea un superusuario con privilegios de Platform Admin."""
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_platform_admin", True)
        extra_fields.setdefault("is_email_verified", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("El superusuario debe tener is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("El superusuario debe tener is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin, TimestampedModel):
    """Usuario de la plataforma NexoFlow autenticado por correo electrónico."""

    email = models.EmailField(unique=True, max_length=254)
    full_name = models.CharField(max_length=150)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_platform_admin = models.BooleanField(default=False, db_index=True)

    is_email_verified = models.BooleanField(default=False)
    email_verified_at = models.DateTimeField(null=True, blank=True)

    # Protección contra ataques de fuerza bruta
    failed_login_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        ordering = ["-created_at"]

    def is_locked(self) -> bool:
        """Indica si la cuenta se encuentra temporalmente bloqueada por intentos fallidos."""
        return bool(self.locked_until and self.locked_until > timezone.now())

    def __str__(self) -> str:
        return self.email


class UserSession(TimestampedModel):
    """Sesión de usuario vinculada a una familia de refresh tokens rotativos."""

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="sessions",
        db_index=True,
    )
    session_family_id = models.UUIDField(default=uuid.uuid4, unique=True, db_index=True)
    current_jti = models.UUIDField(default=uuid.uuid4, db_index=True)
    user_agent = models.CharField(max_length=255, blank=True)
    ip_hash = models.CharField(max_length=64, blank=True)
    absolute_expires_at = models.DateTimeField(db_index=True)
    last_seen_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True, db_index=True)
    revocation_reason = models.CharField(max_length=120, blank=True)
    mfa_verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "revoked_at"], name="idx_session_user_revoked"),
        ]

    def is_valid(self) -> bool:
        """Verifica que la sesión no esté revocada ni haya superado su límite absoluto."""
        now = timezone.now()
        return self.revoked_at is None and self.absolute_expires_at > now


class RefreshTokenRecord(TimestampedModel):
    """Registro de cada refresh token emitido para detectar reutilización (replay)."""

    session = models.ForeignKey(
        UserSession,
        on_delete=models.CASCADE,
        related_name="refresh_tokens",
        db_index=True,
    )
    jti = models.UUIDField(unique=True, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    rotated_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class EmailVerificationToken(TimestampedModel):
    """Token de un solo uso para verificación de correo (almacenado solo como hash SHA-256)."""

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="email_verification_tokens",
        db_index=True,
    )
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)


class PasswordResetToken(TimestampedModel):
    """Token de un solo uso para recuperación de contraseña (almacenado como hash SHA-256)."""

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="password_reset_tokens",
        db_index=True,
    )
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)


class MFADeviceType(models.TextChoices):
    """Tipos de factores MFA nativos soportados en NexoFlow."""

    TOTP = "totp", "Aplicación TOTP"
    WEBAUTHN = "webauthn", "Passkey / WebAuthn"


class UserMFADevice(TimestampedModel):
    """Dispositivo MFA registrado por un usuario (TOTP cifrado o Passkey WebAuthn)."""

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="mfa_devices",
        db_index=True,
    )
    name = models.CharField(max_length=120)
    device_type = models.CharField(
        max_length=16,
        choices=MFADeviceType.choices,
        db_index=True,
    )
    encrypted_secret = models.JSONField(default=dict, blank=True)
    credential_id = models.CharField(max_length=255, blank=True, db_index=True)
    public_key_pem = models.TextField(blank=True)
    sign_count = models.PositiveIntegerField(default=0)
    is_verified = models.BooleanField(default=False, db_index=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "is_verified"], name="idx_mfa_user_verified"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} [{self.device_type}: {self.name}]"


class MFARecoveryCode(TimestampedModel):
    """Código de respaldo de un solo uso para recuperación de MFA (hash SHA-256)."""

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="mfa_recovery_codes",
        db_index=True,
    )
    code_hash = models.CharField(max_length=64, db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]


class SSOProviderConfig(OrganizationScopedModel):
    """Configuración de proveedor SSO OIDC empresarial por organización."""

    name = models.CharField(max_length=120)
    issuer_url = models.URLField(max_length=500)
    authorization_endpoint = models.URLField(max_length=500, blank=True)
    token_endpoint = models.URLField(max_length=500, blank=True)
    jwks_uri = models.URLField(max_length=500, blank=True)
    client_id = models.CharField(max_length=200)
    encrypted_client_secret = models.JSONField(default=dict, blank=True)
    allowed_domains = models.JSONField(default=list, blank=True)
    group_role_mapping_json = models.JSONField(default=dict, blank=True)
    default_role = models.CharField(
        max_length=24,
        choices=OrganizationRole.choices,
        default=OrganizationRole.VIEWER,
    )
    jit_provisioning = models.BooleanField(default=True)
    enforce_sso = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"],
                name="uq_sso_provider_org_name",
            )
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.organization_id})"
