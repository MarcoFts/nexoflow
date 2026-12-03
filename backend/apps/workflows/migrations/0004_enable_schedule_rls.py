"""Migración para habilitar Row-Level Security (RLS) en WorkflowSchedule."""

from django.db import migrations

from apps.core.rls import disable_tenant_rls_sql, enable_tenant_rls_sql


class Migration(migrations.Migration):
    """Habilita y fuerza aislamiento RLS por organización en workflows_workflowschedule."""

    dependencies = [
        ("workflows", "0003_workflowschedule"),
    ]

    operations = [
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("workflows_workflowschedule"),
            reverse_sql=disable_tenant_rls_sql("workflows_workflowschedule"),
        ),
    ]
