"""Add covering indexes for foreign-key lookup and delete/update checks.

Revision ID: 0011_foreign_key_indexes
Revises: 0010_supabase_rls_runtime
"""
from alembic import op

revision = "0011_foreign_key_indexes"
down_revision = "0010_supabase_rls_runtime"
branch_labels = None
depends_on = None


INDEXES = (
    ("ix_expenses_company_staff_fk", "expenses", ["company_id", "staff_profile_id"]),
    ("ix_expenses_submitted_by_user", "expenses", ["submitted_by_user_id"]),
    ("ix_expenses_approved_by_user", "expenses", ["approved_by_user_id"]),
    ("ix_imports_company_finyear_fk", "imports", ["company_id", "financial_year_id"]),
    ("ix_imports_uploaded_by_user", "imports", ["uploaded_by_user_id"]),
    ("ix_imports_accepted_by_user", "imports", ["accepted_by_user_id"]),
    ("ix_imports_reconciled_by_user", "imports", ["reconciled_by_user_id"]),
    ("ix_reminders_company_customer_fk", "reminder_drafts", ["company_id", "customer_id"]),
    ("ix_reminders_created_by_user", "reminder_drafts", ["created_by_user_id"]),
    ("ix_reminders_approved_by_user", "reminder_drafts", ["approved_by_user_id"]),
    ("ix_reporting_facts_source_import_fk", "reporting_facts", ["source_import_id"]),
    ("ix_tasks_company_assignee_fk", "tasks", ["company_id", "assigned_staff_profile_id"]),
    ("ix_tasks_created_by_user", "tasks", ["created_by_user_id"]),
    ("ix_user_sessions_user_company_fk", "user_sessions", ["user_id", "company_id"]),
    ("ix_user_sessions_company_membership_fk", "user_sessions", ["company_id", "membership_id"]),
)


def upgrade() -> None:
    for name, table, columns in INDEXES:
        op.create_index(name, table, columns)


def downgrade() -> None:
    for name, table, _columns in reversed(INDEXES):
        op.drop_index(name, table_name=table)
