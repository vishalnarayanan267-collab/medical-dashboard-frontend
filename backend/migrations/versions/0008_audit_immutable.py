"""Make audit events append-only at the database layer.

Revision ID: 0008_audit_immutable
Revises: 0007_import_reconciliation
"""
from alembic import op

revision = "0008_audit_immutable"
down_revision = "0007_import_reconciliation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        '''
        CREATE OR REPLACE FUNCTION public.lifecare_reject_audit_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog
        AS $$
        BEGIN
            RAISE EXCEPTION 'audit_events are append-only; UPDATE and DELETE are prohibited';
        END;
        $$
        '''
    )
    op.execute(
        '''
        CREATE TRIGGER audit_events_append_only
        BEFORE UPDATE OR DELETE ON audit_events
        FOR EACH ROW EXECUTE FUNCTION public.lifecare_reject_audit_mutation()
        '''
    )
    op.execute("REVOKE ALL PRIVILEGES ON FUNCTION public.lifecare_reject_audit_mutation() FROM PUBLIC")
    op.execute("""
        DO $$
        DECLARE role_name text;
        BEGIN
            FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
                    EXECUTE format('REVOKE ALL PRIVILEGES ON FUNCTION public.lifecare_reject_audit_mutation() FROM %I', role_name);
                END IF;
            END LOOP;
        END
        $$;
    """)


def downgrade() -> None:
    op.execute('DROP TRIGGER IF EXISTS audit_events_append_only ON audit_events')
    op.execute('DROP FUNCTION IF EXISTS public.lifecare_reject_audit_mutation()')
