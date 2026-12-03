"""Migración para habilitar Row-Level Security (RLS) en intelligence."""

from django.db import migrations

from apps.core.rls import disable_tenant_rls_sql, enable_tenant_rls_sql


class Migration(migrations.Migration):
    """Habilita y fuerza aislamiento RLS por organización en intelligence."""

    dependencies = [
        ("intelligence", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("intelligence_aiproviderconfig"),
            reverse_sql=disable_tenant_rls_sql("intelligence_aiproviderconfig"),
        ),
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("intelligence_prompttemplate"),
            reverse_sql=disable_tenant_rls_sql("intelligence_prompttemplate"),
        ),
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("intelligence_aiusagelog"),
            reverse_sql=disable_tenant_rls_sql("intelligence_aiusagelog"),
        ),
    ]
