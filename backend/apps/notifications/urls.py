"""Rutas API de notificaciones y aprobaciones humanas por organización."""

from django.urls import path

from apps.notifications.views import (
    ApprovalDecideView,
    ApprovalListView,
    ApprovalSignedLinkCreateView,
    NotificationListView,
    NotificationReadView,
)

urlpatterns = [
    path("", NotificationListView.as_view(), name="notification-list"),
    path(
        "<uuid:notification_id>/read/",
        NotificationReadView.as_view(),
        name="notification-read",
    ),
    path("approvals/", ApprovalListView.as_view(), name="approval-list"),
    path(
        "approvals/<uuid:approval_id>/decide/",
        ApprovalDecideView.as_view(),
        name="approval-decide",
    ),
    path(
        "approvals/<uuid:approval_id>/signed-link/",
        ApprovalSignedLinkCreateView.as_view(),
        name="approval-signed-link",
    ),
]
