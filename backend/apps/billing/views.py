"""Vistas API del módulo Billing acotadas por organización."""

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.billing.serializers import (
    ChangePlanSerializer,
    SubscriptionSerializer,
    UsageRecordSerializer,
)
from apps.billing.services import (
    change_subscription_plan,
    create_monthly_usage_snapshot,
    get_billing_overview,
)
from apps.organizations.permissions import HasOrganizationPermission


class BillingOverviewView(APIView):
    """Retorna la suscripción actual, consumo frente a cuotas y catálogo de planes."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "org:read"

    @extend_schema(summary="Resumen de facturación y cuotas", tags=["Billing"])
    def get(self, request: Request, org_id) -> Response:
        """Devuelve el estado comercial y de uso de la organización."""
        overview = get_billing_overview(request.organization)
        return Response(
            {
                "subscription": SubscriptionSerializer(overview["subscription"]).data,
                "usage": overview["usage"],
                "plans": overview["plans"],
                "usage_records": UsageRecordSerializer(
                    overview["usage_records"],
                    many=True,
                ).data,
            },
            status=status.HTTP_200_OK,
        )


class BillingChangePlanView(APIView):
    """Actualiza el plan SaaS y cuotas de la organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "org:update"

    @extend_schema(
        request=ChangePlanSerializer,
        summary="Cambiar plan de suscripción",
        tags=["Billing"],
    )
    def post(self, request: Request, org_id) -> Response:
        """Aplica el nuevo nivel de plan y registra auditoría de cambio."""
        serializer = ChangePlanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        sub = change_subscription_plan(
            organization=request.organization,
            actor=request.user,
            plan_tier=serializer.validated_data["plan_tier"],
            billing_email=serializer.validated_data.get("billing_email"),
        )
        return Response(
            {"subscription": SubscriptionSerializer(sub).data},
            status=status.HTTP_200_OK,
        )


class BillingUsageSnapshotView(APIView):
    """Registra un corte auditable de consumo mensual en UsageRecord."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "org:update"

    @extend_schema(summary="Registrar corte de consumo mensual", tags=["Billing"])
    def post(self, request: Request, org_id) -> Response:
        """Guarda instantáneas de consumo de la organización."""
        records = create_monthly_usage_snapshot(
            organization=request.organization,
            actor=request.user,
        )
        return Response(
            {"usage_records": UsageRecordSerializer(records, many=True).data},
            status=status.HTTP_201_CREATED,
        )
