"""Enrutamiento raíz versionado de la API de NexoFlow."""

from django.conf import settings
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.analytics.views import OrganizationDashboardView

urlpatterns = [
    path("api/v1/", include("apps.core.urls")),
    path("api/v1/auth/", include("apps.identity.urls")),
    path(
        "api/v1/organizations/<uuid:org_id>/dashboard/",
        OrganizationDashboardView.as_view(),
        name="organization-dashboard",
    ),
    path(
        "api/v1/organizations/<uuid:org_id>/workflows/",
        include("apps.workflows.urls"),
    ),
    path(
        "api/v1/organizations/<uuid:org_id>/executions/",
        include("apps.execution.urls"),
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
