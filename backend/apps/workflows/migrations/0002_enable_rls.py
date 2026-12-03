"""Migración para habilitar Row-Level Security (RLS) en workflows."""

from django.db import migrations

from apps.core.rls import disable_tenant_rls_sql, enable_tenant_rls_sql


class Migration(migrations.Migration):
    """Habilita y fuerza aislamiento RLS por organización en workflows_workflow y versiones."""

    dependencies = [
        ("workflows", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("workflows_workflow"),
            reverse_sql=disable_tenant_rls_sql("workflows_workflow"),
        ),
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("workflows_workflowversion"),
            reverse_sql=disable_tenant_rls_sql("workflows_workflowversion"),
        ),
    ]
