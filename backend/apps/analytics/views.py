"""Vistas API del módulo de analítica."""

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.services import get_organization_dashboard_summary
from apps.organizations.permissions import HasOrganizationPermission


class OrganizationDashboardView(APIView):
    """Retorna métricas, consumo de recursos y actividad reciente de la organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "org:read"

    @extend_schema(summary="Resumen del Dashboard de la organización", tags=["Analytics"])
    def get(self, request: Request, org_id) -> Response:
        """Devuelve métricas agregadas y actividad reciente filtradas por tenant y RBAC."""
        summary = get_organization_dashboard_summary(
            organization=request.organization,
            user=request.user,
            membership=request.membership,
        )
        return Response(summary, status=status.HTTP_200_OK)
