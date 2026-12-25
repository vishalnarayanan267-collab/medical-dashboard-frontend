"""Create initial LifeCare company-scoped operational schema.

Revision ID: 0001_lifecare_core
Revises:
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_lifecare_core"
down_revision = None
branch_labels = None
depends_on = None

uuid_type = sa.Uuid(as_uuid=True)
json_type = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("slug", name="uq_companies_slug"),
    )
    op.create_table(
        "users",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column("email_normalized", sa.String(254), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("display_name", sa.String(160), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_owner", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("password_changed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("email_normalized", name="uq_users_email_normalized"),
        sa.CheckConstraint("length(email_normalized) > 3", name="ck_users_email_not_empty"),
    )
    op.create_table(
        "memberships",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column("user_id", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("company_id", uuid_type, sa.ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "company_id", name="uq_memberships_user_id_company_id"),
        sa.CheckConstraint("role in ('owner', 'admin', 'reviewer', 'staff')", name="ck_memberships_valid_role"),
    )
    op.create_table(
        "staff_profiles",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column("company_id", uuid_type, sa.ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("user_id", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("employee_code", sa.String(40), nullable=False),
        sa.Column("full_name", sa.String(160), nullable=False),
        sa.Column("designation", sa.String(120), nullable=False),
        sa.Column("responsibilities", sa.Text()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", name="uq_staff_profiles_user_id"),
        sa.UniqueConstraint("company_id", "employee_code", name="uq_staff_profiles_company_id_employee_code"),
        sa.UniqueConstraint("company_id", "id", name="uq_staff_profiles_company_id_id"),
    )
    op.create_table(
        "financial_years",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column("company_id", uuid_type, sa.ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("label", sa.String(9), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("is_closed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("company_id", "label", name="uq_financial_years_company_id_label"),
        sa.UniqueConstraint("company_id", "id", name="uq_financial_years_company_id_id"),
        sa.CheckConstraint("end_date > start_date", name="ck_financial_years_valid_date_range"),
        sa.CheckConstraint("extract(month from start_date) = 4 and extract(day from start_date) = 1", name="ck_financial_years_fy_starts_april_first"),
        sa.CheckConstraint("extract(month from end_date) = 3 and extract(day from end_date) = 31", name="ck_financial_years_fy_ends_march_31"),
    )
    op.create_table(
        "customers",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column("company_id", uuid_type, sa.ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("customer_code", sa.String(80), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("phone_ciphertext", sa.LargeBinary()),
        sa.Column("phone_key_version", sa.String(40)),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("company_id", "customer_code", name="uq_customers_company_id_customer_code"),
        sa.UniqueConstraint("company_id", "id", name="uq_customers_company_id_id"),
    )
    op.create_index("ix_customers_company_name", "customers", ["company_id", "name"])
    op.create_table(
        "imports",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column("company_id", uuid_type, nullable=False),
        sa.Column("financial_year_id", uuid_type, nullable=False),
        sa.Column("report_type", sa.String(50), nullable=False),
        sa.Column("file_sha256", sa.String(64), nullable=False),
        sa.Column("source_filename", sa.String(255), nullable=False),
        sa.Column("uploaded_by_user_id", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="uploaded"),
        sa.Column("row_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("validation_summary", json_type, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("accepted_by_user_id", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id", "financial_year_id"], ["financial_years.company_id", "financial_years.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("company_id", "report_type", "financial_year_id", "file_sha256", name="uq_imports_company_id_report_type_financial_year_id_file_sha256"),
        sa.CheckConstraint("status in ('uploaded', 'validated', 'accepted', 'rejected', 'failed')", name="ck_imports_valid_status"),
        sa.CheckConstraint("length(file_sha256) = 64", name="ck_imports_sha256_length"),
    )
    op.create_index("ix_imports_company_status", "imports", ["company_id", "status"])
    op.create_table(
        "import_rows",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column("import_id", uuid_type, sa.ForeignKey("imports.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.Column("normalized_data", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("import_id", "source_row_number", name="uq_import_rows_import_id_source_row_number"),
        sa.CheckConstraint("source_row_number > 0", name="ck_import_rows_positive_source_row"),
    )
    op.create_index("ix_import_rows_import", "import_rows", ["import_id"])
    op.create_table(
        "audit_events",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column("company_id", uuid_type, sa.ForeignKey("companies.id", ondelete="RESTRICT")),
        sa.Column("actor_user_id", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("resource_type", sa.String(80), nullable=False),
        sa.Column("resource_id", sa.String(80)),
        sa.Column("outcome", sa.String(20), nullable=False),
        sa.Column("request_id", sa.String(36), nullable=False),
        sa.Column("metadata_json", json_type, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_audit_company_time", "audit_events", ["company_id", "created_at"])
    op.create_index("ix_audit_actor_time", "audit_events", ["actor_user_id", "created_at"])
    op.create_table(
        "tasks",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column("company_id", uuid_type, sa.ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("assigned_staff_profile_id", uuid_type),
        sa.Column("created_by_user_id", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("due_date", sa.Date()),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id", "assigned_staff_profile_id"], ["staff_profiles.company_id", "staff_profiles.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("status in ('open', 'in_progress', 'done', 'cancelled')", name="ck_tasks_valid_status"),
    )
    op.create_index("ix_tasks_company_due", "tasks", ["company_id", "due_date"])
    op.create_table(
        "reminder_drafts",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column("company_id", uuid_type, sa.ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("customer_id", uuid_type, nullable=False),
        sa.Column("created_by_user_id", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("approved_by_user_id", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("message_template_key", sa.String(80), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["company_id", "customer_id"], ["customers.company_id", "customers.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("status in ('draft', 'approved', 'cancelled')", name="ck_reminder_drafts_valid_status"),
    )
    op.create_index("ix_reminders_company_status", "reminder_drafts", ["company_id", "status"])


def downgrade() -> None:
    op.drop_index("ix_reminders_company_status", table_name="reminder_drafts")
    op.drop_table("reminder_drafts")
    op.drop_index("ix_tasks_company_due", table_name="tasks")
    op.drop_table("tasks")
    op.drop_index("ix_audit_actor_time", table_name="audit_events")
    op.drop_index("ix_audit_company_time", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index("ix_import_rows_import", table_name="import_rows")
    op.drop_table("import_rows")
    op.drop_index("ix_imports_company_status", table_name="imports")
    op.drop_table("imports")
    op.drop_index("ix_customers_company_name", table_name="customers")
    op.drop_table("customers")
    op.drop_table("financial_years")
    op.drop_table("staff_profiles")
    op.drop_table("memberships")
    op.drop_table("users")
    op.drop_table("companies")
