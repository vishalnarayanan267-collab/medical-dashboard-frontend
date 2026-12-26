"""Add revocable refresh-token sessions with membership consistency.
Revision ID: 0002_user_sessions
Revises: 0001_lifecare_core
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_user_sessions"
down_revision = "0001_lifecare_core"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint("uq_memberships_company_id_id", "memberships", ["company_id", "id"])
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("membership_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("refresh_token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("last_used_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id", "company_id"], ["memberships.user_id", "memberships.company_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["company_id", "membership_id"], ["memberships.company_id", "memberships.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("refresh_token_hash", name="uq_user_sessions_refresh_token_hash"),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])
    op.create_index("ix_user_sessions_company_id", "user_sessions", ["company_id"])
    op.create_index("ix_user_sessions_expires_at", "user_sessions", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_user_sessions_expires_at", table_name="user_sessions")
    op.drop_index("ix_user_sessions_company_id", table_name="user_sessions")
    op.drop_index("ix_user_sessions_user_id", table_name="user_sessions")
    op.drop_table("user_sessions")
    op.drop_constraint("uq_memberships_company_id_id", "memberships", type_="unique")
