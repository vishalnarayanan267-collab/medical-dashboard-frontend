"""Enable PostgreSQL row-level tenant isolation.

Revision ID: 0005_tenant_rls
Revises: 0004_auth_rate_limits
"""
from alembic import op

revision = "0005_tenant_rls"
down_revision = "0004_auth_rate_limits"
branch_labels = None
depends_on = None

COMPANY_TABLES = (
    "staff_profiles",
    "customers",
    "financial_years",
    "imports",
    "audit_events",
    "tasks",
    "reminder_drafts",
    "expenses",
)


def upgrade() -> None:
    for table in COMPANY_TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(
            f'''
            CREATE POLICY tenant_company_scope ON "{table}"
            FOR ALL
            USING (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid)
            WITH CHECK (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid)
            '''
        )

    op.execute('ALTER TABLE "import_rows" ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "import_rows" FORCE ROW LEVEL SECURITY')
    op.execute(
        '''
        CREATE POLICY tenant_import_rows_scope ON "import_rows"
        FOR ALL
        USING (
            EXISTS (
                SELECT 1 FROM "imports"
                WHERE "imports"."id" = "import_rows"."import_id"
                  AND "imports"."company_id" = NULLIF(current_setting('app.current_company_id', true), '')::uuid
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM "imports"
                WHERE "imports"."id" = "import_rows"."import_id"
                  AND "imports"."company_id" = NULLIF(current_setting('app.current_company_id', true), '')::uuid
            )
        )
        '''
    )


def downgrade() -> None:
    op.execute('DROP POLICY IF EXISTS tenant_import_rows_scope ON "import_rows"')
    op.execute('ALTER TABLE "import_rows" NO FORCE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "import_rows" DISABLE ROW LEVEL SECURITY')
    for table in reversed(COMPANY_TABLES):
        op.execute(f'DROP POLICY IF EXISTS tenant_company_scope ON "{table}"')
        op.execute(f'ALTER TABLE "{table}" NO FORCE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY')
