"""Configuración compartida de fixtures para la suite Pytest de NexoFlow."""

import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def _clear_cache_between_tests():
    """Limpia la caché entre pruebas para evitar contaminación de rate limiting."""
    cache.clear()
    yield
    cache.clear()
