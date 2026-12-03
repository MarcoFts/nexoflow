"""Servicios de agregación de métricas del Dashboard por organización."""

from datetime import timedelta

from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.serializers import AuditLogSerializer
from apps.core.tenancy import tenant_transaction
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
            "recent_executions": 0,
            "successful_executions": 0,
            "failed_executions": 0,
            "pending_approvals": 0,
            "avg_execution_ms": 0,
            "active_members": active_members,
            "audit_events_30d": audit_events_30d,
        },
        "resource_usage": {
            "plan": "Starter",
            "executions_used": 0,
            "executions_limit": 1000,
            "active_members": active_members,
            "members_limit": 25,
        },
        "audit_restricted": not can_read_audit,
        "recent_activity": recent_activity,
    }
