"""Migración para habilitar Row-Level Security (RLS) en identity_ssoproviderconfig."""

from django.db import migrations

from apps.core.rls import disable_tenant_rls_sql, enable_tenant_rls_sql


class Migration(migrations.Migration):
    """Habilita y fuerza aislamiento RLS por organización en identity_ssoproviderconfig."""

    dependencies = [
        ("identity", "0002_usersession_mfa_verified_at_mfarecoverycode_and_more"),
    ]

    operations = [
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("identity_ssoproviderconfig"),
            reverse_sql=disable_tenant_rls_sql("identity_ssoproviderconfig"),
        ),
    ]
