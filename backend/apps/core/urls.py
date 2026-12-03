"""Rutas del módulo transversal core."""

from django.urls import path

from apps.core.views import HealthCheckView, LivenessCheckView, ReadinessCheckView

urlpatterns = [
    path("health/", HealthCheckView.as_view(), name="health-check"),
    path("live/", LivenessCheckView.as_view(), name="live-check"),
    path("ready/", ReadinessCheckView.as_view(), name="ready-check"),
]
