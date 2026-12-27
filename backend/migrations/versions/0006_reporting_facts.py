"""Add canonical reporting facts promoted from accepted imports.

Revision ID: 0006_reporting_facts
Revises: 0005_tenant_rls
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0006_reporting_facts"
down_revision = "0005_tenant_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reporting_facts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("financial_year_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_import_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("report_type", sa.String(length=50), nullable=False),
        sa.Column("business_key", sa.String(length=200), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=True),
        sa.Column("normalized_data", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("company_id", "financial_year_id", "report_type", "business_key",
                            name="uq_reporting_facts_company_id_financial_year_id_report_type_business_key"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id", "financial_year_id"],
                                ["financial_years.company_id", "financial_years.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["source_import_id"], ["imports.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("report_type in ('sales_invoices', 'receipts', 'purchases', 'inventory')",
                           name="ck_reporting_facts_valid_report_type"),
        sa.CheckConstraint("source_row_number > 0", name="ck_reporting_facts_positive_source_row"),
    )
    op.create_index(
        "ix_reporting_facts_company_fy_type_date",
        "reporting_facts",
        ["company_id", "financial_year_id", "report_type", "business_date"],
    )
    op.execute('ALTER TABLE "reporting_facts" ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "reporting_facts" FORCE ROW LEVEL SECURITY')
    op.execute(
        '''
        CREATE POLICY tenant_company_scope ON "reporting_facts"
        FOR ALL
        USING (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid)
        WITH CHECK (company_id = NULLIF(current_setting('app.current_company_id', true), '')::uuid)
        '''
    )


def downgrade() -> None:
    op.execute('DROP POLICY IF EXISTS tenant_company_scope ON "reporting_facts"')
    op.execute('ALTER TABLE "reporting_facts" NO FORCE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "reporting_facts" DISABLE ROW LEVEL SECURITY')
    op.drop_index("ix_reporting_facts_company_fy_type_date", table_name="reporting_facts")
    op.drop_table("reporting_facts")
