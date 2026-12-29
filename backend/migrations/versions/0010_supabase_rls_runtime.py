"""Harden Supabase global-table RLS and optimize tenant policy expressions.

Revision ID: 0010_supabase_rls_runtime
Revises: 0009_lifecare_app_grants
"""
from alembic import op

revision = "0010_supabase_rls_runtime"
down_revision = "0009_lifecare_app_grants"
branch_labels = None
depends_on = None

GLOBAL_TABLES = (
    "companies",
    "users",
    "memberships",
    "user_sessions",
    "auth_rate_limits",
    "alembic_version",
)

COMPANY_TABLES = (
    "staff_profiles",
    "customers",
    "financial_years",
    "imports",
    "audit_events",
    "tasks",
    "reminder_drafts",
    "expenses",
    "reporting_facts",
)

OLD_COMPANY_POLICY = (
    "company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid"
)
NEW_COMPANY_POLICY = (
    "company_id = NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid"
)


def upgrade() -> None:
    # Global identity/authentication tables require pre-tenant lookup during
    # login and refresh. Keep RLS enabled but grant a role-scoped backend policy.
    for table in GLOBAL_TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')

    for table in GLOBAL_TABLES[:-1]:
        op.execute(
            f'''
            CREATE POLICY lifecare_backend_access ON "{table}"
            FOR ALL TO lifecare_app
            USING (current_user = 'lifecare_app')
            WITH CHECK (current_user = 'lifecare_app')
            '''
        )

    # Alembic metadata is writable only by the migration role; the API has no
    # table privileges on it and no policy permitting its access.
    op.execute(
        '''
        CREATE POLICY lifecare_migrator_metadata ON "alembic_version"
        FOR ALL TO lifecare_migrator
        USING (current_user = 'lifecare_migrator')
        WITH CHECK (current_user = 'lifecare_migrator')
        '''
    )

    # Wrap the stable per-transaction setting in a scalar SELECT so PostgreSQL
    # can evaluate it as an InitPlan rather than once per row.
    for table in COMPANY_TABLES:
        op.execute(
            f'''
            ALTER POLICY tenant_company_scope ON "{table}"
            TO lifecare_app
            USING ({NEW_COMPANY_POLICY})
            WITH CHECK ({NEW_COMPANY_POLICY})
            '''
        )

    new_import_rows_policy = '''
        EXISTS (
            SELECT 1 FROM "imports"
            WHERE "imports"."id" = "import_rows"."import_id"
              AND "imports"."company_id" =
                  NULLIF((SELECT current_setting('app.current_company_id', true)), '')::uuid
        )
    '''
    op.execute(
        f'''
        ALTER POLICY tenant_import_rows_scope ON "import_rows"
        TO lifecare_app
        USING ({new_import_rows_policy})
        WITH CHECK ({new_import_rows_policy})
        '''
    )


def downgrade() -> None:
    for table in GLOBAL_TABLES[:-1]:
        op.execute(f'DROP POLICY IF EXISTS lifecare_backend_access ON "{table}"')
    op.execute('DROP POLICY IF EXISTS lifecare_migrator_metadata ON "alembic_version"')
    for table in GLOBAL_TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')

    for table in COMPANY_TABLES:
        op.execute(
            f'''
            ALTER POLICY tenant_company_scope ON "{table}"
            TO PUBLIC
            USING ({OLD_COMPANY_POLICY})
            WITH CHECK ({OLD_COMPANY_POLICY})
            '''
        )

    old_import_rows_policy = '''
        EXISTS (
            SELECT 1 FROM "imports"
            WHERE "imports"."id" = "import_rows"."import_id"
              AND "imports"."company_id" =
                  NULLIF(current_setting('app.current_company_id', true), '')::uuid
        )
    '''
    op.execute(
        f'''
        ALTER POLICY tenant_import_rows_scope ON "import_rows"
        TO PUBLIC
        USING ({old_import_rows_policy})
        WITH CHECK ({old_import_rows_policy})
        '''
    )
