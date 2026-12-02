"""Pruebas del endpoint de salud del sistema y correlación de peticiones."""

import pytest
from django.urls import reverse
from rest_framework import status


@pytest.mark.django_db
def test_health_check_ok(client, monkeypatch):
    """Debe devolver 200 OK y X-Correlation-ID cuando DB y Redis responden."""
    monkeypatch.setattr("apps.core.views._check_database", lambda: "ok")
    monkeypatch.setattr("apps.core.views._check_redis", lambda: "ok")

    response = client.get(reverse("health-check"))

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["status"] == "ok"
    assert response.json()["checks"] == {"database": "ok", "redis": "ok"}
    assert "X-Correlation-ID" in response.headers


@pytest.mark.django_db
def test_health_check_degraded_when_redis_fails(client, monkeypatch):
    """Debe devolver 503 Service Unavailable si Redis falla sin filtrar detalles."""
    monkeypatch.setattr("apps.core.views._check_database", lambda: "ok")
    monkeypatch.setattr("apps.core.views._check_redis", lambda: "error")

    response = client.get(reverse("health-check"))

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json()["status"] == "degraded"
    assert response.json()["checks"] == {"database": "ok", "redis": "error"}


@pytest.mark.django_db
def test_health_check_preserves_incoming_correlation_id(client, monkeypatch):
    """Debe propagar el X-Correlation-ID entrante en la respuesta."""
    monkeypatch.setattr("apps.core.views._check_database", lambda: "ok")
    monkeypatch.setattr("apps.core.views._check_redis", lambda: "ok")

    response = client.get(reverse("health-check"), HTTP_X_CORRELATION_ID="req-test-123")

    assert response.status_code == status.HTTP_200_OK
    assert response.headers["X-Correlation-ID"] == "req-test-123"
