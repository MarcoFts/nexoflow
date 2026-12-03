"""Vistas API para gestión de organizaciones, miembros, RBAC y auditoría."""

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import AuditLog
from apps.audit.serializers import AuditLogSerializer
from apps.core.tenancy import tenant_transaction
from apps.organizations.models import Membership, Organization
from apps.organizations.permissions import HasOrganizationPermission
from apps.organizations.serializers import (
    AddMemberSerializer,
    MembershipSerializer,
    OrganizationCreateSerializer,
    OrganizationSerializer,
    OrganizationUpdateSerializer,
    UpdateMemberRoleSerializer,
)
from apps.organizations.services import (
    add_member,
    create_organization,
    remove_member,
    update_member_role,
    update_organization,
)


class OrganizationListCreateView(APIView):
    """Lista las organizaciones del usuario actual o crea una nueva."""

    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Listar organizaciones del usuario", tags=["Organizations"])
    def get(self, request: Request) -> Response:
        """Retorna las organizaciones donde el usuario es miembro activo (o Platform Admin)."""
        if request.user.is_platform_admin:
            orgs = Organization.objects.filter(is_active=True)
        else:
            orgs = Organization.objects.filter(
                is_active=True,
                organizations_membership_set__user=request.user,
                organizations_membership_set__is_active=True,
            ).distinct()
        return Response(
            {"organizations": OrganizationSerializer(orgs, many=True).data},
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        request=OrganizationCreateSerializer,
        summary="Crear organización",
        tags=["Organizations"],
    )
    def post(self, request: Request) -> Response:
        """Crea una organización y asigna al creador como Organization Owner."""
        serializer = OrganizationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        org, membership = create_organization(
            actor=request.user,
            name=serializer.validated_data["name"],
            slug=serializer.validated_data.get("slug") or None,
        )
        return Response(
            {
                "organization": OrganizationSerializer(org).data,
                "membership": MembershipSerializer(membership).data,
            },
            status=status.HTTP_201_CREATED,
        )


class OrganizationDetailView(APIView):
    """Consulta o actualiza una organización específica validando permisos RBAC."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    def get_permissions(self):
        if self.request.method == "PATCH":
            self.required_permission = "org:update"
        else:
            self.required_permission = "org:read"
        return super().get_permissions()

    @extend_schema(summary="Detalle de organización", tags=["Organizations"])
    def get(self, request: Request, org_id) -> Response:
        """Devuelve el detalle de la organización autorizada."""
        return Response(
            {"organization": OrganizationSerializer(request.organization).data},
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        request=OrganizationUpdateSerializer,
        summary="Actualizar organización",
        tags=["Organizations"],
    )
    def patch(self, request: Request, org_id) -> Response:
        """Actualiza nombre o configuración de la organización."""
        serializer = OrganizationUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        org = update_organization(
            organization=request.organization,
            actor=request.user,
            data=serializer.validated_data,
        )
        return Response(
            {"organization": OrganizationSerializer(org).data},
            status=status.HTTP_200_OK,
        )


class OrganizationMemberListCreateView(APIView):
    """Lista miembros de una organización o agrega uno nuevo."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    def get_permissions(self):
        if self.request.method == "POST":
            self.required_permission = "org:manage_members"
        else:
            self.required_permission = "org:read"
        return super().get_permissions()

    @extend_schema(summary="Listar miembros de la organización", tags=["Organizations"])
    def get(self, request: Request, org_id) -> Response:
        """Lista los miembros activos filtrados por organización."""
        members = (
            Membership.objects.for_organization(request.organization.id)
            .select_related("user")
            .filter(is_active=True)
        )
        return Response(
            {"members": MembershipSerializer(members, many=True).data},
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        request=AddMemberSerializer,
        summary="Agregar miembro a organización",
        tags=["Organizations"],
    )
    def post(self, request: Request, org_id) -> Response:
        """Agrega un usuario existente con el rol indicado."""
        serializer = AddMemberSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = add_member(
            organization=request.organization,
            actor=request.user,
            actor_membership=request.membership,
            email=serializer.validated_data["email"],
            role=serializer.validated_data["role"],
        )
        return Response(
            {"member": MembershipSerializer(membership).data},
            status=status.HTTP_201_CREATED,
        )


class OrganizationMemberDetailView(APIView):
    """Modifica rol o remueve a un miembro de la organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "org:manage_members"

    def _get_target_membership(self, request: Request, member_id) -> Membership:
        target = (
            Membership.objects.for_organization(request.organization.id)
            .select_related("user")
            .filter(id=member_id, is_active=True)
            .first()
        )
        if target is None:
            raise NotFound("Membresía no encontrada en esta organización.")
        return target

    @extend_schema(
        request=UpdateMemberRoleSerializer,
        summary="Actualizar rol de miembro",
        tags=["Organizations"],
    )
    def patch(self, request: Request, org_id, member_id) -> Response:
        """Actualiza el rol RBAC del miembro indicado."""
        target = self._get_target_membership(request, member_id)
        serializer = UpdateMemberRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = update_member_role(
            organization=request.organization,
            actor=request.user,
            actor_membership=request.membership,
            target_membership=target,
            new_role=serializer.validated_data["role"],
        )
        return Response(
            {"member": MembershipSerializer(updated).data},
            status=status.HTTP_200_OK,
        )

    @extend_schema(summary="Remover miembro de organización", tags=["Organizations"])
    def delete(self, request: Request, org_id, member_id) -> Response:
        """Desactiva la membresía indicada dentro de la organización."""
        target = self._get_target_membership(request, member_id)
        remove_member(
            organization=request.organization,
            actor=request.user,
            actor_membership=request.membership,
            target_membership=target,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class OrganizationAuditLogListView(APIView):
    """Consulta el registro de auditoría de una organización dentro de contexto RLS."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "audit:read"

    @extend_schema(summary="Listar auditoría de organización", tags=["Audit"])
    def get(self, request: Request, org_id) -> Response:
        """Retorna los eventos de auditoría de la organización bajo tenant_transaction."""
        with tenant_transaction(request.organization.id):
            logs = list(
                AuditLog.objects.select_related("actor")
                .filter(organization_id=request.organization.id)
                .order_by("-created_at")[:50]
            )
            data = AuditLogSerializer(logs, many=True).data
        return Response({"results": data}, status=status.HTTP_200_OK)
