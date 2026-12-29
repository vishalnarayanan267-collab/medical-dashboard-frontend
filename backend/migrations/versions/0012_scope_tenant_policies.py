"""Restrict every company policy explicitly to the API runtime role.

Revision ID: 0012_scope_tenant_policies
Revises: 0011_foreign_key_indexes
"""
from alembic import op

revision = "0012_scope_tenant_policies"
down_revision = "0011_foreign_key_indexes"
branch_labels = None
depends_on = None

TENANT_TABLES = (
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


def upgrade() -> None:
    for table in TENANT_TABLES:
        op.execute(
            f'''
            ALTER POLICY tenant_company_scope ON "{table}"
            TO lifecare_app
            '''
        )
    op.execute(
        '''
        ALTER POLICY tenant_import_rows_scope ON "import_rows"
        TO lifecare_app
        '''
    )


def downgrade() -> None:
    for table in TENANT_TABLES:
        op.execute(
            f'''
            ALTER POLICY tenant_company_scope ON "{table}"
            TO PUBLIC
            '''
        )
    op.execute(
        '''
        ALTER POLICY tenant_import_rows_scope ON "import_rows"
        TO PUBLIC
        '''
    )
