"""Grant runtime DML only on LifeCare application tables.

Revision ID: 0009_lifecare_app_grants
Revises: 0008_audit_immutable
"""
from alembic import op

revision = "0009_lifecare_app_grants"
down_revision = "0008_audit_immutable"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM PUBLIC")
    op.execute("""
        DO $$
        DECLARE role_name text;
        BEGIN
            FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
                    EXECUTE format('REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM %I', role_name);
                END IF;
            END LOOP;
        END
        $$;
    """)
    op.execute("REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC")
    op.execute("""
        DO $$
        DECLARE role_name text;
        BEGIN
            FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
                    EXECUTE format('REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM %I', role_name);
                END IF;
            END LOOP;
        END
        $$;
    """)
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE companies, users, memberships, staff_profiles, financial_years, customers, imports, import_rows, audit_events, tasks, reminder_drafts, user_sessions, expenses, auth_rate_limits, reporting_facts TO lifecare_app")
    op.execute("GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO lifecare_app")


def downgrade() -> None:
    op.execute("REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM lifecare_app")
    op.execute("REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM lifecare_app")
