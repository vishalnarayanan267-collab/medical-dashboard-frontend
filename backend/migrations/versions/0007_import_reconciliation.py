"""Add owner-controlled import reconciliation state.

Revision ID: 0007_import_reconciliation
Revises: 0006_reporting_facts
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0007_import_reconciliation"
down_revision = "0006_reporting_facts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("imports", sa.Column("reconciliation_status", sa.String(length=20), nullable=False, server_default="pending"))
    op.add_column("imports", sa.Column("control_row_count", sa.Integer(), nullable=True))
    op.add_column("imports", sa.Column("control_total", sa.Numeric(14, 2), nullable=True))
    op.add_column("imports", sa.Column("reconciled_by_user_id", sa.Uuid(as_uuid=True), nullable=True))
    op.add_column("imports", sa.Column("reconciled_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("imports", sa.Column("reconciliation_summary", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False, server_default=sa.text("'{}'::jsonb")))
    op.create_foreign_key(
        "fk_imports_reconciled_by_user_id_users",
        "imports", "users", ["reconciled_by_user_id"], ["id"], ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_imports_valid_reconciliation_status",
        "imports",
        "reconciliation_status in ('pending', 'matched', 'mismatch')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_imports_valid_reconciliation_status", "imports", type_="check")
    op.drop_constraint("fk_imports_reconciled_by_user_id_users", "imports", type_="foreignkey")
    op.drop_column("imports", "reconciliation_summary")
    op.drop_column("imports", "reconciled_at")
    op.drop_column("imports", "reconciled_by_user_id")
    op.drop_column("imports", "control_total")
    op.drop_column("imports", "control_row_count")
    op.drop_column("imports", "reconciliation_status")
