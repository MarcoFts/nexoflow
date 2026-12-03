"""Servicios de agregación de métricas del Dashboard y analítica avanzada."""

from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.db.models import Avg, Count, Max, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.serializers import AuditLogSerializer
from apps.billing.services import get_current_usage_metrics, get_or_create_subscription
from apps.core.tenancy import tenant_transaction
from apps.data_engine.models import DataPipelineRun
from apps.execution.models import ExecutionStatus, NodeExecution, WorkflowExecution
from apps.intelligence.models import AIUsageLog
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
    subscription = get_or_create_subscription(organization)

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
            "plan": subscription.get_plan_tier_display(),
            "executions_used": recent_executions,
            "executions_limit": subscription.executions_limit,
            "active_members": active_members,
            "members_limit": subscription.members_limit,
        },
        "audit_restricted": not can_read_audit,
        "recent_activity": recent_activity,
    }


def get_organization_analytics_report(
    *,
    organization: Organization,
    days: int = 30,
) -> dict[str, Any]:
    """Genera reporte histórico de ejecuciones, rendimiento por nodo y consumo IA/Datos."""
    bounded_days = days if days in {7, 14, 30, 90} else 30
    since = timezone.now() - timedelta(days=bounded_days)
    subscription = get_or_create_subscription(organization)
    usage = get_current_usage_metrics(organization)

    with tenant_transaction(organization.id):
        exec_qs = WorkflowExecution.objects.for_organization(organization.id).filter(
            created_at__gte=since
        )
        totals = exec_qs.aggregate(
            total=Count("id"),
            completed=Count("id", filter=Q(status=ExecutionStatus.COMPLETED)),
            failed=Count("id", filter=Q(status=ExecutionStatus.FAILED)),
            cancelled=Count("id", filter=Q(status=ExecutionStatus.CANCELLED)),
            avg_ms=Avg("duration_ms", filter=Q(status=ExecutionStatus.COMPLETED)),
        )
        total_execs = totals["total"] or 0
        completed_execs = totals["completed"] or 0
        failed_execs = totals["failed"] or 0
        cancelled_execs = totals["cancelled"] or 0
        success_rate = round((completed_execs / total_execs) * 100, 2) if total_execs else 100.0

        daily_qs = (
            exec_qs.annotate(day=TruncDate("created_at"))
            .values("day")
            .annotate(
                total=Count("id"),
                completed=Count("id", filter=Q(status=ExecutionStatus.COMPLETED)),
                failed=Count("id", filter=Q(status=ExecutionStatus.FAILED)),
                avg_ms=Avg("duration_ms", filter=Q(status=ExecutionStatus.COMPLETED)),
            )
            .order_by("day")
        )
        daily_series = [
            {
                "date": row["day"].isoformat(),
                "total": row["total"],
                "completed": row["completed"],
                "failed": row["failed"],
                "avg_duration_ms": int(round(row["avg_ms"] or 0)),
            }
            for row in daily_qs
            if row["day"] is not None
        ]

        node_qs = (
            NodeExecution.objects.for_organization(organization.id)
            .filter(created_at__gte=since)
            .values("node_type")
            .annotate(
                runs=Count("id"),
                failed=Count("id", filter=Q(status=ExecutionStatus.FAILED)),
                avg_ms=Avg("duration_ms"),
                max_ms=Max("duration_ms"),
            )
            .order_by("-runs")
        )
        node_performance = [
            {
                "node_type": row["node_type"],
                "runs": row["runs"],
                "failed": row["failed"],
                "avg_duration_ms": int(round(row["avg_ms"] or 0)),
                "max_duration_ms": int(row["max_ms"] or 0),
            }
            for row in node_qs
        ]

        top_wf_qs = (
            exec_qs.values("workflow__name")
            .annotate(
                runs=Count("id"),
                completed=Count("id", filter=Q(status=ExecutionStatus.COMPLETED)),
                failed=Count("id", filter=Q(status=ExecutionStatus.FAILED)),
                avg_ms=Avg("duration_ms", filter=Q(status=ExecutionStatus.COMPLETED)),
            )
            .order_by("-runs")[:10]
        )
        top_workflows = [
            {
                "workflow_name": row["workflow__name"],
                "runs": row["runs"],
                "completed": row["completed"],
                "failed": row["failed"],
                "avg_duration_ms": int(round(row["avg_ms"] or 0)),
            }
            for row in top_wf_qs
        ]

        ai_agg = (
            AIUsageLog.objects.for_organization(organization.id)
            .filter(created_at__gte=since, succeeded=True)
            .aggregate(tokens=Sum("total_tokens"), cost=Sum("estimated_cost_usd"))
        )
        data_agg = (
            DataPipelineRun.objects.for_organization(organization.id)
            .filter(created_at__gte=since)
            .aggregate(avg_quality=Avg("quality_score"))
        )

    return {
        "period_days": bounded_days,
        "kpis": {
            "total_executions": total_execs,
            "completed_executions": completed_execs,
            "failed_executions": failed_execs,
            "cancelled_executions": cancelled_execs,
            "success_rate_pct": success_rate,
            "avg_execution_ms": int(round(totals["avg_ms"] or 0)),
            "ai_total_tokens": ai_agg["tokens"] or 0,
            "ai_total_cost_usd": f"{(ai_agg['cost'] or Decimal('0')):.6f}",
            "data_avg_quality_score": round(float(data_agg["avg_quality"] or 100.0), 2),
        },
        "daily_series": daily_series,
        "node_performance": node_performance,
        "top_workflows": top_workflows,
        "quota_usage": {
            "plan_tier": subscription.plan_tier,
            "plan_display_name": subscription.get_plan_tier_display(),
            "executions_used": usage["executions_used"],
            "executions_limit": subscription.executions_limit,
            "ai_tokens_used": usage["ai_tokens_used"],
            "ai_tokens_limit": subscription.ai_tokens_limit,
            "active_members": usage["active_members"],
            "members_limit": subscription.members_limit,
            "integrations_used": usage["integrations_used"],
            "integrations_limit": subscription.integrations_limit,
        },
    }
