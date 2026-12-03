"""Servicios de agregación de métricas del Dashboard por organización."""

from datetime import timedelta

from django.db.models import Avg, Count, Q
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.serializers import AuditLogSerializer
from apps.core.tenancy import tenant_transaction
from apps.execution.models import ExecutionStatus, WorkflowExecution
from apps.organizations.models import Membership, Organization
from apps.organizations.rbac import has_permission
from apps.workflows.models import Workflow, WorkflowStatus


def get_organization_dashboard_summary(
    *,
    organization: Organization,
    user,
    membership: Membership | None,
) -> dict:
    """Calcula el resumen operativo de la organización dentro de contexto RLS."""
    with tenant_transaction(organization.id):
        total_workflows = (
            Workflow.objects.for_organization(organization.id)
            .exclude(status=WorkflowStatus.ARCHIVED)
            .count()
        )
        active_members = (
            Membership.objects.for_organization(organization.id).filter(is_active=True).count()
        )

        since_30d = timezone.now() - timedelta(days=30)
        exec_stats = (
            WorkflowExecution.objects.for_organization(organization.id)
            .filter(created_at__gte=since_30d)
            .aggregate(
                recent_executions=Count("id"),
                successful_executions=Count("id", filter=Q(status=ExecutionStatus.COMPLETED)),
                failed_executions=Count("id", filter=Q(status=ExecutionStatus.FAILED)),
                pending_approvals=Count(
                    "id",
                    filter=Q(
                        status__in=[
                            ExecutionStatus.PENDING,
                            ExecutionStatus.RUNNING,
                            ExecutionStatus.WAITING_APPROVAL,
                        ]
                    ),
                ),
                avg_ms=Avg("duration_ms", filter=Q(status=ExecutionStatus.COMPLETED)),
            )
        )
        recent_executions = exec_stats["recent_executions"] or 0
        successful_executions = exec_stats["successful_executions"] or 0
        failed_executions = exec_stats["failed_executions"] or 0
        pending_approvals = exec_stats["pending_approvals"] or 0
        avg_execution_ms = int(round(exec_stats["avg_ms"] or 0))

        audit_events_30d = AuditLog.objects.filter(
            organization_id=organization.id,
            created_at__gte=since_30d,
        ).count()

        can_read_audit = has_permission(user, membership, "audit:read")
        if can_read_audit:
            recent_logs = list(
                AuditLog.objects.select_related("actor")
                .filter(organization_id=organization.id)
                .order_by("-created_at")[:10]
            )
            recent_activity = AuditLogSerializer(recent_logs, many=True).data
        else:
            recent_activity = []

    return {
        "organization": {
            "id": str(organization.id),
            "name": organization.name,
            "slug": organization.slug,
        },
        "metrics": {
            "total_workflows": total_workflows,
            "recent_executions": recent_executions,
            "successful_executions": successful_executions,
            "failed_executions": failed_executions,
            "pending_approvals": pending_approvals,
            "avg_execution_ms": avg_execution_ms,
            "active_members": active_members,
            "audit_events_30d": audit_events_30d,
        },
        "resource_usage": {
            "plan": "Starter",
            "executions_used": recent_executions,
            "executions_limit": 1000,
            "active_members": active_members,
            "members_limit": 25,
        },
        "audit_restricted": not can_read_audit,
        "recent_activity": recent_activity,
    }
