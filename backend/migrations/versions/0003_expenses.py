"""Add company-scoped expense requests and approvals.

Revision ID: 0003_expenses
Revises: 0002_user_sessions
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_expenses"
down_revision = "0002_user_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "expenses",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("staff_profile_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("submitted_by_user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("expense_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="submitted"),
        sa.Column("approved_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("amount > 0", name="ck_expenses_positive_amount"),
        sa.CheckConstraint("status in ('submitted', 'approved', 'rejected')", name="ck_expenses_valid_status"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id", "staff_profile_id"], ["staff_profiles.company_id", "staff_profiles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["submitted_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["approved_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_expenses_company_date", "expenses", ["company_id", "expense_date"])
    op.create_index("ix_expenses_company_status", "expenses", ["company_id", "status"])


def downgrade() -> None:
    op.drop_index("ix_expenses_company_status", table_name="expenses")
    op.drop_index("ix_expenses_company_date", table_name="expenses")
    op.drop_table("expenses")
