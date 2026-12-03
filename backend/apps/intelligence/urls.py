"""Rutas API del módulo AI Intelligence acotadas a una organización."""

from django.urls import path

from apps.intelligence.views import (
    AICopilotDiagnoseView,
    AICopilotGenerateWorkflowView,
    AIPlaygroundView,
    AIProviderDeleteView,
    AIProviderListCreateView,
    AIRoutingPolicyDeleteView,
    AIRoutingPolicyListCreateView,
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
    path(
        "routing-policies/",
        AIRoutingPolicyListCreateView.as_view(),
        name="ai-routing-policy-list-create",
    ),
    path(
        "routing-policies/<uuid:policy_id>/",
        AIRoutingPolicyDeleteView.as_view(),
        name="ai-routing-policy-delete",
    ),
    path("prompts/", PromptTemplateListCreateView.as_view(), name="ai-prompt-list-create"),
    path("usage/", AIUsageSummaryView.as_view(), name="ai-usage-summary"),
    path("playground/", AIPlaygroundView.as_view(), name="ai-playground"),
    path(
        "copilot/generate-workflow/",
        AICopilotGenerateWorkflowView.as_view(),
        name="ai-copilot-generate-workflow",
    ),
    path(
        "copilot/diagnose/",
        AICopilotDiagnoseView.as_view(),
        name="ai-copilot-diagnose",
    ),
]
