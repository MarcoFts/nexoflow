"""Rutas del módulo transversal core."""

from django.urls import path

from apps.core.views import HealthCheckView, LivenessCheckView, MetricsView, ReadinessCheckView

urlpatterns = [
    path("health/", HealthCheckView.as_view(), name="health-check"),
    path("live/", LivenessCheckView.as_view(), name="live-check"),
    path("ready/", ReadinessCheckView.as_view(), name="ready-check"),
    path("metrics/", MetricsView.as_view(), name="prometheus-metrics"),
]
