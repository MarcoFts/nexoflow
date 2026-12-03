"""Migración de backfill de cadena hash AuditLog, trigger append-only y RLS SIEM."""

from django.db import migrations

from apps.audit.services import GENESIS_PREV_HASH, compute_audit_entry_hash
from apps.core.rls import disable_tenant_rls_sql, enable_tenant_rls_sql

_CREATE_APPEND_ONLY_TRIGGER_SQL = """
CREATE OR REPLACE FUNCTION audit_auditlog_prevent_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'audit_auditlog es append-only: no se permite UPDATE ni DELETE.';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_audit_auditlog_append_only ON audit_auditlog;
CREATE TRIGGER trg_audit_auditlog_append_only
BEFORE UPDATE OR DELETE ON audit_auditlog
FOR EACH ROW
EXECUTE FUNCTION audit_auditlog_prevent_mutation();
"""

_DROP_APPEND_ONLY_TRIGGER_SQL = """
DROP TRIGGER IF EXISTS trg_audit_auditlog_append_only ON audit_auditlog;
DROP FUNCTION IF EXISTS audit_auditlog_prevent_mutation();
"""


def _backfill_audit_chain(apps, schema_editor) -> None:
    """Rellena sequence_number, prev_hash y entry_hash en filas históricas por organización."""
    AuditLog = apps.get_model("audit", "AuditLog")
    Organization = apps.get_model("organizations", "Organization")
    conn = schema_editor.connection

    with conn.cursor() as cursor:
        # 1. Filas globales sin organización (sequence_number = 0)
        cursor.execute("SELECT set_config('app.current_org_id', '', true);")
        for row in AuditLog.objects.filter(organization__isnull=True).order_by("created_at"):
            entry_hash = compute_audit_entry_hash(
                org_id="",
                sequence_number=0,
                prev_hash=GENESIS_PREV_HASH,
                action=row.action,
                resource_type=row.resource_type,
                resource_id=row.resource_id,
                actor_id=str(row.actor_id) if row.actor_id else "",
                correlation_id=row.correlation_id,
                metadata=row.metadata or {},
            )
            AuditLog.objects.filter(id=row.id).update(
                sequence_number=0,
                prev_hash=GENESIS_PREV_HASH,
                entry_hash=entry_hash,
            )

        # 2. Filas por organización encadenadas cronológicamente
        for org_id in Organization.objects.values_list("id", flat=True):
            cursor.execute("SELECT set_config('app.current_org_id', %s, true);", [str(org_id)])
            prev_hash = GENESIS_PREV_HASH
            seq = 1
            for row in AuditLog.objects.filter(organization_id=org_id).order_by("created_at"):
                entry_hash = compute_audit_entry_hash(
                    org_id=str(org_id),
                    sequence_number=seq,
                    prev_hash=prev_hash,
                    action=row.action,
                    resource_type=row.resource_type,
                    resource_id=row.resource_id,
                    actor_id=str(row.actor_id) if row.actor_id else "",
                    correlation_id=row.correlation_id,
                    metadata=row.metadata or {},
                )
                AuditLog.objects.filter(id=row.id).update(
                    sequence_number=seq,
                    prev_hash=prev_hash,
                    entry_hash=entry_hash,
                )
                prev_hash = entry_hash
                seq += 1

        cursor.execute("SELECT set_config('app.current_org_id', '', true);")


class Migration(migrations.Migration):
    """Instala cadena hash en AuditLog, trigger append-only y RLS en SIEMExportConfig."""

    dependencies = [
        ("audit", "0004_siemexportconfig_auditlog_entry_hash_and_more"),
        ("organizations", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(_backfill_audit_chain, migrations.RunPython.noop),
        migrations.RunSQL(
            sql=_CREATE_APPEND_ONLY_TRIGGER_SQL,
            reverse_sql=_DROP_APPEND_ONLY_TRIGGER_SQL,
        ),
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("audit_siemexportconfig"),
            reverse_sql=disable_tenant_rls_sql("audit_siemexportconfig"),
        ),
    ]
