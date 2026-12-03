"""Rutas API del módulo AI Intelligence acotadas a una organización."""

from django.urls import path

from apps.intelligence.views import (
    AIPlaygroundView,
    AIProviderDeleteView,
    AIProviderListCreateView,
    AIUsageSummaryView,
    PromptTemplateListCreateView,
)

urlpatterns = [
    path("providers/", AIProviderListCreateView.as_view(), name="ai-provider-list-create"),
    path(
        "providers/<uuid:provider_id>/",
        AIProviderDeleteView.as_view(),
        name="ai-provider-delete",
    ),
    path("prompts/", PromptTemplateListCreateView.as_view(), name="ai-prompt-list-create"),
    path("usage/", AIUsageSummaryView.as_view(), name="ai-usage-summary"),
    path("playground/", AIPlaygroundView.as_view(), name="ai-playground"),
]
