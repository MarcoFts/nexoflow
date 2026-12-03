"""Enrutamiento raíz versionado de la API de NexoFlow."""

from django.conf import settings
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.analytics.views import (
    OrganizationAnalyticsReportView,
    OrganizationDashboardView,
)
from apps.integrations.views import WebhookIngestPublicView
from apps.notifications.views import SignedApprovalPublicView

urlpatterns = [
    path("api/v1/", include("apps.core.urls")),
    path("api/v1/auth/", include("apps.identity.urls")),
    path(
        "api/v1/organizations/<uuid:org_id>/dashboard/",
        OrganizationDashboardView.as_view(),
        name="organization-dashboard",
    ),
    path(
        "api/v1/organizations/<uuid:org_id>/analytics/report/",
        OrganizationAnalyticsReportView.as_view(),
        name="organization-analytics-report",
    ),
    path(
        "api/v1/organizations/<uuid:org_id>/workflows/",
        include("apps.workflows.urls"),
    ),
    path(
        "api/v1/organizations/<uuid:org_id>/executions/",
        include("apps.execution.urls"),
    ),
    path(
        "api/v1/organizations/<uuid:org_id>/integrations/",
        include("apps.integrations.urls"),
    ),
    path(
        "api/v1/organizations/<uuid:org_id>/intelligence/",
        include("apps.intelligence.urls"),
    ),
    path(
        "api/v1/organizations/<uuid:org_id>/data-engine/",
        include("apps.data_engine.urls"),
    ),
    path(
        "api/v1/organizations/<uuid:org_id>/notifications/",
        include("apps.notifications.urls"),
    ),
    path(
        "api/v1/organizations/<uuid:org_id>/billing/",
        include("apps.billing.urls"),
    ),
    path(
        "api/v1/webhooks/organizations/<uuid:org_id>/ingest/<str:public_token>/",
        WebhookIngestPublicView.as_view(),
        name="webhook-ingest",
    ),
    path(
        "api/v1/approvals/organizations/<uuid:org_id>/signed/",
        SignedApprovalPublicView.as_view(),
        name="approval-signed-public",
    ),
    path("api/v1/organizations/", include("apps.organizations.urls")),
    path("api/v1/schema/", SpectacularAPIView.as_view(), name="api-schema"),
]

# La documentación interactiva solo se expone cuando DEBUG está habilitado
if settings.DEBUG:
    urlpatterns += [
        path(
            "api/v1/docs/",
            SpectacularSwaggerView.as_view(url_name="api-schema"),
            name="api-docs",
        ),
    ]
