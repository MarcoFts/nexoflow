"""Vistas API del módulo de analítica."""

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.services import (
    get_organization_analytics_report,
    get_organization_dashboard_summary,
)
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


class OrganizationAnalyticsReportView(APIView):
    """Retorna analítica histórica, tiempos por nodo y cuotas operativas."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "org:read"

    @extend_schema(summary="Reporte avanzado de Analytics", tags=["Analytics"])
    def get(self, request: Request, org_id) -> Response:
        """Calcula series temporales, tiempos por nodo y consumo por período."""
        raw_days = request.query_params.get("days", "30")
        try:
            days = int(raw_days)
        except ValueError:
            days = 30
        report = get_organization_analytics_report(
            organization=request.organization,
            days=days,
        )
        return Response(report, status=status.HTTP_200_OK)
