"""Rutas API del módulo de integraciones acotadas a una organización."""

from django.urls import path

from apps.integrations.views import (
    IntegrationDetailView,
    IntegrationListCreateView,
    IntegrationRotateSecretsView,
    IntegrationTestView,
    WebhookDeliveryListView,
    WebhookEndpointDeleteView,
    WebhookEndpointListCreateView,
    WebhookEndpointRotateSecretView,
)

urlpatterns = [
    path("", IntegrationListCreateView.as_view(), name="integration-list-create"),
    path(
        "webhooks/",
        WebhookEndpointListCreateView.as_view(),
        name="webhook-endpoint-list-create",
    ),
    path(
        "webhooks/deliveries/",
        WebhookDeliveryListView.as_view(),
        name="webhook-delivery-list",
    ),
    path(
        "webhooks/<uuid:endpoint_id>/",
        WebhookEndpointDeleteView.as_view(),
        name="webhook-endpoint-delete",
    ),
    path(
        "webhooks/<uuid:endpoint_id>/rotate-secret/",
        WebhookEndpointRotateSecretView.as_view(),
        name="webhook-endpoint-rotate-secret",
    ),
    path(
        "<uuid:integration_id>/",
        IntegrationDetailView.as_view(),
        name="integration-detail",
    ),
    path(
        "<uuid:integration_id>/test/",
        IntegrationTestView.as_view(),
        name="integration-test",
    ),
    path(
        "<uuid:integration_id>/rotate-secrets/",
        IntegrationRotateSecretsView.as_view(),
        name="integration-rotate-secrets",
    ),
]
