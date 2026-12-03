"""Migración para habilitar Row-Level Security (RLS) en execution."""

from django.db import migrations

from apps.core.rls import disable_tenant_rls_sql, enable_tenant_rls_sql


class Migration(migrations.Migration):
    """Habilita y fuerza aislamiento RLS por organización en execution."""

    dependencies = [
        ("execution", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("execution_workflowexecution"),
            reverse_sql=disable_tenant_rls_sql("execution_workflowexecution"),
        ),
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("execution_nodeexecution"),
            reverse_sql=disable_tenant_rls_sql("execution_nodeexecution"),
        ),
    ]
