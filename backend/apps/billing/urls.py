"""Rutas API del módulo Billing acotadas por organización."""

from django.urls import path

from apps.billing.views import (
    BillingChangePlanView,
    BillingOverviewView,
    BillingUsageSnapshotView,
)

urlpatterns = [
    path("", BillingOverviewView.as_view(), name="billing-overview"),
    path("plan/", BillingChangePlanView.as_view(), name="billing-change-plan"),
    path("snapshot/", BillingUsageSnapshotView.as_view(), name="billing-usage-snapshot"),
]
