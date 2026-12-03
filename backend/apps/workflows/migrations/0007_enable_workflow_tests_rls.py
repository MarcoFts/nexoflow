"""Migración para habilitar RLS en WorkflowTestCase y WorkflowTestRun."""

from django.db import migrations

from apps.core.rls import disable_tenant_rls_sql, enable_tenant_rls_sql


class Migration(migrations.Migration):
    """Habilita y fuerza aislamiento RLS por organización en tablas de testing."""

    dependencies = [
        ("workflows", "0006_workflow_require_passing_tests_to_activate_and_more"),
    ]

    operations = [
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("workflows_workflowtestcase"),
            reverse_sql=disable_tenant_rls_sql("workflows_workflowtestcase"),
        ),
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("workflows_workflowtestrun"),
            reverse_sql=disable_tenant_rls_sql("workflows_workflowtestrun"),
        ),
    ]
