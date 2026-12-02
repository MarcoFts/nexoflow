"""Enrutamiento raíz versionado de la API de NexoFlow."""

from django.conf import settings
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path("api/v1/", include("apps.core.urls")),
    path("api/v1/auth/", include("apps.identity.urls")),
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
