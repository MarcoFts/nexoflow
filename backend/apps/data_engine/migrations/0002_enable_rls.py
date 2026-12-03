"""Migración para habilitar Row-Level Security (RLS) en data_engine."""

from django.db import migrations

from apps.core.rls import disable_tenant_rls_sql, enable_tenant_rls_sql


class Migration(migrations.Migration):
    """Habilita y fuerza aislamiento RLS por organización en data_engine."""

    dependencies = [
        ("data_engine", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("data_engine_datapipeline"),
            reverse_sql=disable_tenant_rls_sql("data_engine_datapipeline"),
        ),
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("data_engine_datapipelinerun"),
            reverse_sql=disable_tenant_rls_sql("data_engine_datapipelinerun"),
        ),
    ]
