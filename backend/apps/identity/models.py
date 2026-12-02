"""Modelos de usuarios, sesiones activas, rotación de refresh tokens y verificación."""

import uuid

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.utils import timezone

from apps.core.models import TimestampedModel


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
