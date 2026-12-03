"""Rutas de autenticación e identidad bajo /api/v1/auth/."""

from django.urls import path

from apps.identity.views import (
    CsrfInitView,
    LoginView,
    LogoutAllView,
    LogoutView,
    MeView,
    MFADeviceDetailView,
    MFADeviceListView,
    MFAStepUpView,
    MFATOTPConfirmView,
    MFATOTPEnrollView,
    MFAVerifyLoginView,
    MFAWebAuthnAuthOptionsView,
    MFAWebAuthnRegisterOptionsView,
    MFAWebAuthnRegisterVerifyView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    RefreshTokenView,
    RegisterView,
    SessionDetailView,
    SessionListView,
    SSOLoginCallbackView,
    SSOLoginStartView,
    VerifyEmailView,
)

urlpatterns = [
    path("csrf/", CsrfInitView.as_view(), name="auth-csrf"),
    path("register/", RegisterView.as_view(), name="auth-register"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("refresh/", RefreshTokenView.as_view(), name="auth-refresh"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("logout-all/", LogoutAllView.as_view(), name="auth-logout-all"),
    path("me/", MeView.as_view(), name="auth-me"),
    path("sessions/", SessionListView.as_view(), name="auth-sessions"),
    path("sessions/<uuid:session_id>/", SessionDetailView.as_view(), name="auth-session-detail"),
    path("verify-email/", VerifyEmailView.as_view(), name="auth-verify-email"),
    path("mfa/devices/", MFADeviceListView.as_view(), name="auth-mfa-devices"),
    path(
        "mfa/devices/<uuid:device_id>/",
        MFADeviceDetailView.as_view(),
        name="auth-mfa-device-detail",
    ),
    path("mfa/totp/enroll/", MFATOTPEnrollView.as_view(), name="auth-mfa-totp-enroll"),
    path("mfa/totp/confirm/", MFATOTPConfirmView.as_view(), name="auth-mfa-totp-confirm"),
    path(
        "mfa/webauthn/register/options/",
        MFAWebAuthnRegisterOptionsView.as_view(),
        name="auth-mfa-webauthn-register-options",
    ),
    path(
        "mfa/webauthn/register/verify/",
        MFAWebAuthnRegisterVerifyView.as_view(),
        name="auth-mfa-webauthn-register-verify",
    ),
    path(
        "mfa/webauthn/auth/options/",
        MFAWebAuthnAuthOptionsView.as_view(),
        name="auth-mfa-webauthn-auth-options",
    ),
    path("mfa/verify/", MFAVerifyLoginView.as_view(), name="auth-mfa-verify"),
    path("mfa/step-up/", MFAStepUpView.as_view(), name="auth-mfa-step-up"),
    path("sso/oidc/start/", SSOLoginStartView.as_view(), name="auth-sso-oidc-start"),
    path("sso/oidc/callback/", SSOLoginCallbackView.as_view(), name="auth-sso-oidc-callback"),
    path(
        "password-reset/request/",
        PasswordResetRequestView.as_view(),
        name="auth-password-reset-request",
    ),
    path(
        "password-reset/confirm/",
        PasswordResetConfirmView.as_view(),
        name="auth-password-reset-confirm",
    ),
]
