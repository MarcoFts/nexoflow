"""Vistas API para workflows, catálogo de nodos, versionado y validación DAG."""

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.tenancy import tenant_transaction
from apps.organizations.permissions import HasOrganizationPermission
from apps.workflows.models import Workflow, WorkflowSchedule, WorkflowTestCase, WorkflowTestRun
from apps.workflows.node_schemas import NODE_TYPE_CATALOG
from apps.workflows.serializers import (
    WorkflowCreateSerializer,
    WorkflowScheduleCreateSerializer,
    WorkflowScheduleSerializer,
    WorkflowScheduleUpdateSerializer,
    WorkflowSerializer,
    WorkflowShadowConfigSerializer,
    WorkflowTestCaseCreateSerializer,
    WorkflowTestCaseSerializer,
    WorkflowTestRunSerializer,
    WorkflowUpdateSerializer,
    WorkflowValidateSerializer,
    WorkflowVersionCreateSerializer,
    WorkflowVersionSerializer,
)
from apps.workflows.services import (
    archive_workflow,
    configure_workflow_shadow,
    create_workflow,
    create_workflow_schedule,
    create_workflow_version,
    delete_workflow_schedule,
    get_workflow_shadow_report,
    promote_workflow_shadow,
    update_workflow,
    update_workflow_schedule,
)
from apps.workflows.tester import run_workflow_test_suite, validate_assertions
from apps.workflows.validator import validate_workflow_definition


def _get_org_workflow(request: Request, workflow_id) -> Workflow:
    """Obtiene un workflow perteneciente a la organización activa validada."""
    workflow = (
        Workflow.objects.for_organization(request.organization.id).filter(id=workflow_id).first()
    )
    if workflow is None:
        raise NotFound("Workflow no encontrado en esta organización.")
    return workflow


class WorkflowNodeTypeListView(APIView):
    """Retorna el catálogo oficial de los 10 tipos de nodos y sus contratos I/O."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:read"

    @extend_schema(summary="Listar catálogo de nodos soportados", tags=["Workflows"])
    def get(self, request: Request, org_id) -> Response:
        """Retorna los 10 tipos iniciales de nodos con su esquema por defecto."""
        return Response({"node_types": NODE_TYPE_CATALOG}, status=status.HTTP_200_OK)


class WorkflowListCreateView(APIView):
    """Lista los workflows de la organización o crea uno nuevo con su versión v1."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    def get_permissions(self):
        if self.request.method == "POST":
            self.required_permission = "workflows:write"
        else:
            self.required_permission = "workflows:read"
        return super().get_permissions()

    @extend_schema(summary="Listar workflows de la organización", tags=["Workflows"])
    def get(self, request: Request, org_id) -> Response:
        """Lista los workflows filtrados por organización dentro de contexto RLS."""
        with tenant_transaction(request.organization.id):
            workflows = list(
                Workflow.objects.for_organization(request.organization.id).order_by("-updated_at")
            )
            data = WorkflowSerializer(workflows, many=True).data
        return Response({"workflows": data}, status=status.HTTP_200_OK)

    @extend_schema(
        request=WorkflowCreateSerializer,
        summary="Crear workflow",
        tags=["Workflows"],
    )
    def post(self, request: Request, org_id) -> Response:
        """Crea un workflow y su versión inicial v1."""
        serializer = WorkflowCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        workflow, version = create_workflow(
            organization=request.organization,
            actor=request.user,
            name=serializer.validated_data["name"],
            slug=serializer.validated_data.get("slug") or None,
            description=serializer.validated_data.get("description", ""),
            definition=serializer.validated_data.get("definition"),
        )
        return Response(
            {
                "workflow": WorkflowSerializer(workflow).data,
                "latest_version": WorkflowVersionSerializer(version).data,
            },
            status=status.HTTP_201_CREATED,
        )


class WorkflowDetailView(APIView):
    """Consulta, actualiza o archiva un workflow específico."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    def get_permissions(self):
        if self.request.method in {"PATCH", "DELETE"}:
            self.required_permission = "workflows:write"
        else:
            self.required_permission = "workflows:read"
        return super().get_permissions()

    @extend_schema(summary="Detalle de workflow y su última versión", tags=["Workflows"])
    def get(self, request: Request, org_id, workflow_id) -> Response:
        """Retorna el workflow y su versión vigente dentro de contexto RLS."""
        with tenant_transaction(request.organization.id):
            workflow = _get_org_workflow(request, workflow_id)
            latest_version = workflow.versions.order_by("-version_number").first()
            payload = {
                "workflow": WorkflowSerializer(workflow).data,
                "latest_version": (
                    WorkflowVersionSerializer(latest_version).data if latest_version else None
                ),
            }
        return Response(payload, status=status.HTTP_200_OK)

    @extend_schema(
        request=WorkflowUpdateSerializer,
        summary="Actualizar workflow",
        tags=["Workflows"],
    )
    def patch(self, request: Request, org_id, workflow_id) -> Response:
        """Actualiza nombre, descripción o estado del workflow."""
        workflow = _get_org_workflow(request, workflow_id)
        serializer = WorkflowUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = update_workflow(
            organization=request.organization,
            workflow=workflow,
            actor=request.user,
            data=serializer.validated_data,
        )
        return Response({"workflow": WorkflowSerializer(updated).data}, status=status.HTTP_200_OK)

    @extend_schema(summary="Archivar workflow", tags=["Workflows"])
    def delete(self, request: Request, org_id, workflow_id) -> Response:
        """Archiva el workflow conservando su historial inmutable de versiones."""
        workflow = _get_org_workflow(request, workflow_id)
        archive_workflow(organization=request.organization, workflow=workflow, actor=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkflowVersionListCreateView(APIView):
    """Lista el historial inmutable de versiones o crea una nueva versión."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    def get_permissions(self):
        if self.request.method == "POST":
            self.required_permission = "workflows:write"
        else:
            self.required_permission = "workflows:read"
        return super().get_permissions()

    @extend_schema(summary="Historial de versiones del workflow", tags=["Workflows"])
    def get(self, request: Request, org_id, workflow_id) -> Response:
        """Retorna todas las versiones inmutables del workflow ordenadas de reciente a antigua."""
        with tenant_transaction(request.organization.id):
            workflow = _get_org_workflow(request, workflow_id)
            versions = list(workflow.versions.select_related("created_by").all())
            data = WorkflowVersionSerializer(versions, many=True).data
        return Response({"versions": data}, status=status.HTTP_200_OK)

    @extend_schema(
        request=WorkflowVersionCreateSerializer,
        summary="Guardar nueva versión inmutable",
        tags=["Workflows"],
    )
    def post(self, request: Request, org_id, workflow_id) -> Response:
        """Valida el grafo y persiste una nueva versión inmutable."""
        workflow = _get_org_workflow(request, workflow_id)
        serializer = WorkflowVersionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        version, validation = create_workflow_version(
            organization=request.organization,
            workflow=workflow,
            actor=request.user,
            definition=serializer.validated_data["definition"],
            changelog=serializer.validated_data.get("changelog", ""),
        )
        return Response(
            {
                "version": WorkflowVersionSerializer(version).data,
                "validation": validation,
            },
            status=status.HTTP_201_CREATED,
        )


class WorkflowValidateView(APIView):
    """Valida una definición de grafo DAG antes de guardarla o ejecutarla."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:read"

    @extend_schema(
        request=WorkflowValidateSerializer,
        summary="Validar grafo de workflow",
        tags=["Workflows"],
    )
    def post(self, request: Request, org_id, workflow_id) -> Response:
        """Ejecuta validación estructural, de contratos y aciclicidad sobre el grafo."""
        _get_org_workflow(request, workflow_id)
        serializer = WorkflowValidateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validation = validate_workflow_definition(serializer.validated_data["definition"])
        return Response(validation, status=status.HTTP_200_OK)


class OrganizationScheduleListView(APIView):
    """Lista todas las programaciones cron activas o pausadas de la organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:read"

    @extend_schema(summary="Listar programaciones cron de la organización", tags=["Workflows"])
    def get(self, request: Request, org_id) -> Response:
        """Retorna todas las programaciones cron dentro de contexto RLS."""
        with tenant_transaction(request.organization.id):
            qs = (
                WorkflowSchedule.objects.for_organization(request.organization.id)
                .select_related("workflow")
                .order_by("next_run_at", "-created_at")
            )
            data = WorkflowScheduleSerializer(list(qs), many=True).data
        return Response({"schedules": data}, status=status.HTTP_200_OK)


class WorkflowScheduleListCreateView(APIView):
    """Lista y crea programaciones cron para un workflow específico."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    def get_permissions(self):
        """Exige workflows:write para crear y workflows:read para listar."""
        if self.request.method == "POST":
            self.required_permission = "workflows:write"
        else:
            self.required_permission = "workflows:read"
        return super().get_permissions()

    @extend_schema(summary="Listar programaciones del workflow", tags=["Workflows"])
    def get(self, request: Request, org_id, workflow_id) -> Response:
        """Lista las programaciones cron de un workflow."""
        with tenant_transaction(request.organization.id):
            workflow = _get_org_workflow(request, workflow_id)
            schedules = list(workflow.schedules.select_related("workflow").all())
            data = WorkflowScheduleSerializer(schedules, many=True).data
        return Response({"schedules": data}, status=status.HTTP_200_OK)

    @extend_schema(
        request=WorkflowScheduleCreateSerializer,
        summary="Crear programación cron de workflow",
        tags=["Workflows"],
    )
    def post(self, request: Request, org_id, workflow_id) -> Response:
        """Crea una programación cron validada para el workflow."""
        workflow = _get_org_workflow(request, workflow_id)
        serializer = WorkflowScheduleCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        schedule = create_workflow_schedule(
            organization=request.organization,
            workflow=workflow,
            actor=request.user,
            **serializer.validated_data,
        )
        return Response(
            {"schedule": WorkflowScheduleSerializer(schedule).data},
            status=status.HTTP_201_CREATED,
        )


class WorkflowScheduleDetailView(APIView):
    """Actualiza o elimina una programación cron específica de un workflow."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:write"

    def _get_schedule(self, request: Request, workflow_id, schedule_id) -> WorkflowSchedule:
        """Obtiene la programación verificando pertenencia al workflow y organización."""
        schedule = (
            WorkflowSchedule.objects.for_organization(request.organization.id)
            .select_related("workflow")
            .filter(workflow_id=workflow_id, id=schedule_id)
            .first()
        )
        if schedule is None:
            raise NotFound("Programación cron no encontrada en este workflow.")
        return schedule

    @extend_schema(
        request=WorkflowScheduleUpdateSerializer,
        summary="Actualizar programación cron",
        tags=["Workflows"],
    )
    def patch(self, request: Request, org_id, workflow_id, schedule_id) -> Response:
        """Actualiza expresión cron, zona horaria o estado activo."""
        schedule = self._get_schedule(request, workflow_id, schedule_id)
        serializer = WorkflowScheduleUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = update_workflow_schedule(
            organization=request.organization,
            schedule=schedule,
            actor=request.user,
            data=serializer.validated_data,
        )
        return Response(
            {"schedule": WorkflowScheduleSerializer(updated).data},
            status=status.HTTP_200_OK,
        )

    @extend_schema(summary="Eliminar programación cron", tags=["Workflows"])
    def delete(self, request: Request, org_id, workflow_id, schedule_id) -> Response:
        """Elimina la programación cron indicada."""
        schedule = self._get_schedule(request, workflow_id, schedule_id)
        delete_workflow_schedule(
            organization=request.organization,
            schedule=schedule,
            actor=request.user,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkflowShadowConfigView(APIView):
    """Configura la versión sombra y el porcentaje de muestreo de un workflow."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:write"

    @extend_schema(
        request=WorkflowShadowConfigSerializer,
        summary="Configurar Shadow Mode",
        tags=["Workflows"],
    )
    def patch(self, request: Request, org_id, workflow_id) -> Response:
        """Asigna o desactiva Shadow Mode para el workflow."""
        workflow = _get_org_workflow(request, workflow_id)
        serializer = WorkflowShadowConfigSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = configure_workflow_shadow(
            organization=request.organization,
            workflow=workflow,
            actor=request.user,
            shadow_version_id=serializer.validated_data.get("shadow_version_id"),
            shadow_sample_rate=serializer.validated_data.get("shadow_sample_rate", 0),
        )
        return Response({"workflow": WorkflowSerializer(updated).data}, status=status.HTTP_200_OK)


class WorkflowShadowReportView(APIView):
    """Retorna métricas comparadas y diff JSON entre ejecuciones Live y Shadow."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:read"

    @extend_schema(summary="Reporte Shadow Diff", tags=["Workflows"])
    def get(self, request: Request, org_id, workflow_id) -> Response:
        """Obtiene el reporte comparativo Live vs Shadow del workflow."""
        workflow = _get_org_workflow(request, workflow_id)
        report = get_workflow_shadow_report(organization=request.organization, workflow=workflow)
        return Response(report, status=status.HTTP_200_OK)


class WorkflowShadowPromoteView(APIView):
    """Promueve la versión sombra actual a versión de producción."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:write"

    @extend_schema(summary="Promover versión sombra a producción", tags=["Workflows"])
    def post(self, request: Request, org_id, workflow_id) -> Response:
        """Crea una nueva versión activa basada en la versión sombra y limpia el shadow."""
        workflow = _get_org_workflow(request, workflow_id)
        new_version = promote_workflow_shadow(
            organization=request.organization,
            workflow=workflow,
            actor=request.user,
        )
        workflow.refresh_from_db()
        return Response(
            {
                "workflow": WorkflowSerializer(workflow).data,
                "version": WorkflowVersionSerializer(new_version).data,
            },
            status=status.HTTP_200_OK,
        )


class WorkflowTestCaseListCreateView(APIView):
    """Lista o crea casos de prueba unitaria declarativos para un workflow."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    def get_permissions(self):
        self.required_permission = (
            "workflows:write" if self.request.method == "POST" else "workflows:read"
        )
        return super().get_permissions()

    @extend_schema(summary="Listar casos de prueba de workflow", tags=["Workflows"])
    def get(self, request: Request, org_id, workflow_id) -> Response:
        workflow = _get_org_workflow(request, workflow_id)
        with tenant_transaction(request.organization.id):
            cases = list(
                WorkflowTestCase.objects.for_organization(request.organization.id)
                .filter(workflow=workflow)
                .order_by("-created_at")
            )
        return Response(
            {"test_cases": WorkflowTestCaseSerializer(cases, many=True).data},
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        request=WorkflowTestCaseCreateSerializer,
        summary="Crear caso de prueba de workflow",
        tags=["Workflows"],
    )
    def post(self, request: Request, org_id, workflow_id) -> Response:
        workflow = _get_org_workflow(request, workflow_id)
        serializer = WorkflowTestCaseCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        assertions = validate_assertions(data.get("assertions_json"))

        with tenant_transaction(request.organization.id):
            if (
                WorkflowTestCase.objects.for_organization(request.organization.id)
                .filter(workflow=workflow, name=data["name"].strip())
                .exists()
            ):
                from rest_framework.exceptions import ValidationError

                raise ValidationError({"name": "Ya existe un caso de prueba con ese nombre."})
            case = WorkflowTestCase.objects.create(
                organization=request.organization,
                workflow=workflow,
                name=data["name"].strip(),
                description=str(data.get("description", "")).strip(),
                trigger_payload_json=dict(data.get("trigger_payload_json") or {}),
                node_mocks_json=dict(data.get("node_mocks_json") or {}),
                assertions_json=assertions,
                is_active=bool(data.get("is_active", True)),
                created_by=request.user,
            )
        return Response(
            {"test_case": WorkflowTestCaseSerializer(case).data},
            status=status.HTTP_201_CREATED,
        )


class WorkflowTestCaseDetailView(APIView):
    """Actualiza o elimina un caso de prueba de workflow."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:write"

    @extend_schema(summary="Eliminar caso de prueba de workflow", tags=["Workflows"])
    def delete(self, request: Request, org_id, workflow_id, test_case_id) -> Response:
        workflow = _get_org_workflow(request, workflow_id)
        with tenant_transaction(request.organization.id):
            case = (
                WorkflowTestCase.objects.for_organization(request.organization.id)
                .filter(workflow=workflow, id=test_case_id)
                .first()
            )
            if case is None:
                raise NotFound("Caso de prueba no encontrado.")
            case.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkflowTestRunExecuteView(APIView):
    """Ejecuta en sandbox un caso o toda la suite activa de un workflow."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:execute"

    @extend_schema(summary="Ejecutar suite de pruebas del workflow", tags=["Workflows"])
    def post(self, request: Request, org_id, workflow_id) -> Response:
        workflow = _get_org_workflow(request, workflow_id)
        body = request.data if isinstance(request.data, dict) else {}
        summary = run_workflow_test_suite(
            organization=request.organization,
            workflow=workflow,
            actor=request.user,
            version_id=body.get("version_id"),
            test_case_id=body.get("test_case_id"),
        )
        return Response(
            {
                "workflow_version_id": summary["workflow_version_id"],
                "version_number": summary["version_number"],
                "all_passed": summary["all_passed"],
                "total": summary["total"],
                "passed_count": summary["passed_count"],
                "failed_count": summary["failed_count"],
                "runs": WorkflowTestRunSerializer(summary["runs"], many=True).data,
            },
            status=status.HTTP_200_OK,
        )


class WorkflowTestRunListView(APIView):
    """Lista los resultados recientes de ejecuciones de pruebas del workflow."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:read"

    @extend_schema(summary="Listar historial de ejecuciones de prueba", tags=["Workflows"])
    def get(self, request: Request, org_id, workflow_id) -> Response:
        workflow = _get_org_workflow(request, workflow_id)
        with tenant_transaction(request.organization.id):
            runs = list(
                WorkflowTestRun.objects.for_organization(request.organization.id)
                .select_related("test_case", "workflow_version")
                .filter(workflow=workflow)
                .order_by("-created_at")[:30]
            )
        return Response(
            {"runs": WorkflowTestRunSerializer(runs, many=True).data},
            status=status.HTTP_200_OK,
        )
