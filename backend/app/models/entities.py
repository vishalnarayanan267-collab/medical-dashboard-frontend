from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer,
    LargeBinary, Numeric, String, Text, UniqueConstraint, Uuid, func
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from .base import Base

JSON_DOCUMENT = JSON().with_variant(JSONB, "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = (UniqueConstraint("slug"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email_normalized"),
        CheckConstraint("length(email_normalized) > 3", name="email_not_empty"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    email_normalized: Mapped[str] = mapped_column(String(254), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_owner: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint("user_id", "company_id"),
        UniqueConstraint("company_id", "id"),
        CheckConstraint("role in ('owner', 'admin', 'reviewer', 'staff')", name="valid_role"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    company_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class StaffProfile(Base):
    __tablename__ = "staff_profiles"
    __table_args__ = (
        UniqueConstraint("user_id"),
        UniqueConstraint("company_id", "employee_code"),
        UniqueConstraint("company_id", "id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    company_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False)
    user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"))
    employee_code: Mapped[str] = mapped_column(String(40), nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    designation: Mapped[str] = mapped_column(String(120), nullable=False)
    responsibilities: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class FinancialYear(Base):
    __tablename__ = "financial_years"
    __table_args__ = (
        UniqueConstraint("company_id", "label"),
        UniqueConstraint("company_id", "id"),
        CheckConstraint("end_date > start_date", name="valid_date_range"),
        CheckConstraint("extract(month from start_date) = 4 and extract(day from start_date) = 1", name="fy_starts_april_first"),
        CheckConstraint("extract(month from end_date) = 3 and extract(day from end_date) = 31", name="fy_ends_march_31"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    company_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False)
    label: Mapped[str] = mapped_column(String(9), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("company_id", "customer_code"),
        Index("ix_customers_company_name", "company_id", "name"),
        UniqueConstraint("company_id", "id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    company_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False)
    customer_code: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    phone_key_version: Mapped[str | None] = mapped_column(String(40))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class ImportBatch(Base):
    __tablename__ = "imports"
    __table_args__ = (
        UniqueConstraint("company_id", "report_type", "financial_year_id", "file_sha256"),
        ForeignKeyConstraint(["company_id", "financial_year_id"], ["financial_years.company_id", "financial_years.id"], ondelete="RESTRICT"),
        CheckConstraint("status in ('uploaded', 'validated', 'accepted', 'rejected', 'failed')", name="valid_status"),
        CheckConstraint("reconciliation_status in ('pending', 'matched', 'mismatch')", name="valid_reconciliation_status"),
        CheckConstraint("length(file_sha256) = 64", name="sha256_length"),
        Index("ix_imports_company_status", "company_id", "status"),
        Index("ix_imports_company_finyear_fk", "company_id", "financial_year_id"),
        Index("ix_imports_uploaded_by_user", "uploaded_by_user_id"),
        Index("ix_imports_accepted_by_user", "accepted_by_user_id"),
        Index("ix_imports_reconciled_by_user", "reconciled_by_user_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    company_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False)
    financial_year_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    report_type: Mapped[str] = mapped_column(String(50), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    source_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    uploaded_by_user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="uploaded")
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    validation_summary: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False, default=dict)
    accepted_by_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reconciliation_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    control_row_count: Mapped[int | None] = mapped_column(Integer)
    control_total: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    reconciled_by_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"))
    reconciled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reconciliation_summary: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class ImportRow(Base):
    __tablename__ = "import_rows"
    __table_args__ = (
        UniqueConstraint("import_id", "source_row_number"),
        CheckConstraint("source_row_number > 0", name="positive_source_row"),
        Index("ix_import_rows_import", "import_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    import_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("imports.id", ondelete="RESTRICT"), nullable=False)
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    normalized_data: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_company_time", "company_id", "created_at"),
        Index("ix_audit_actor_time", "actor_user_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    company_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"))
    actor_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"))
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(80))
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)
    request_id: Mapped[str] = mapped_column(String(36), nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint("status in ('open', 'in_progress', 'done', 'cancelled')", name="valid_status"),
        Index("ix_tasks_company_due", "company_id", "due_date"),
        Index("ix_tasks_company_assignee_fk", "company_id", "assigned_staff_profile_id"),
        Index("ix_tasks_created_by_user", "created_by_user_id"),
        ForeignKeyConstraint(["company_id", "assigned_staff_profile_id"], ["staff_profiles.company_id", "staff_profiles.id"], ondelete="RESTRICT"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    company_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    assigned_staff_profile_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    created_by_user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class ReminderDraft(Base):
    __tablename__ = "reminder_drafts"
    __table_args__ = (
        CheckConstraint("status in ('draft', 'approved', 'cancelled')", name="valid_status"),
        Index("ix_reminders_company_status", "company_id", "status"),
        Index("ix_reminders_company_customer_fk", "company_id", "customer_id"),
        Index("ix_reminders_created_by_user", "created_by_user_id"),
        Index("ix_reminders_approved_by_user", "approved_by_user_id"),
        ForeignKeyConstraint(["company_id", "customer_id"], ["customers.company_id", "customers.id"], ondelete="RESTRICT"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    company_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False)
    customer_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_by_user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    approved_by_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"))
    message_template_key: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserSession(Base):
    __tablename__ = "user_sessions"
    __table_args__ = (
        UniqueConstraint("refresh_token_hash"),
        Index("ix_user_sessions_user_id", "user_id"),
        Index("ix_user_sessions_company_id", "company_id"),
        Index("ix_user_sessions_expires_at", "expires_at"),
        Index("ix_user_sessions_user_company_fk", "user_id", "company_id"),
        Index("ix_user_sessions_company_membership_fk", "company_id", "membership_id"),
        ForeignKeyConstraint(["user_id", "company_id"], ["memberships.user_id", "memberships.company_id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["company_id", "membership_id"], ["memberships.company_id", "memberships.id"], ondelete="CASCADE"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    company_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    membership_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    refresh_token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Expense(Base):
    __tablename__ = "expenses"
    __table_args__ = (
        CheckConstraint("amount > 0", name="positive_amount"),
        CheckConstraint("status in ('submitted', 'approved', 'rejected')", name="valid_status"),
        Index("ix_expenses_company_date", "company_id", "expense_date"),
        Index("ix_expenses_company_status", "company_id", "status"),
        Index("ix_expenses_company_staff_fk", "company_id", "staff_profile_id"),
        Index("ix_expenses_submitted_by_user", "submitted_by_user_id"),
        Index("ix_expenses_approved_by_user", "approved_by_user_id"),
        ForeignKeyConstraint(
            ["company_id", "staff_profile_id"],
            ["staff_profiles.company_id", "staff_profiles.id"],
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    company_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False)
    staff_profile_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    submitted_by_user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    expense_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="submitted")
    approved_by_user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())



class AuthRateLimit(Base):
    __tablename__ = "auth_rate_limits"
    __table_args__ = (
        CheckConstraint("attempts >= 0", name="non_negative_attempts"),
        Index("ix_auth_rate_limits_updated_at", "updated_at"),
    )

    key_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    bucket_type: Mapped[str] = mapped_column(String(20), nullable=False)
    window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    blocked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class ReportingFact(Base):
    __tablename__ = "reporting_facts"
    __table_args__ = (
        UniqueConstraint("company_id", "financial_year_id", "report_type", "business_key", name="uq_reporting_fact_key"),
        ForeignKeyConstraint(
            ["company_id", "financial_year_id"],
            ["financial_years.company_id", "financial_years.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["source_import_id"], ["imports.id"], ondelete="RESTRICT"),
        CheckConstraint("report_type in ('sales_invoices', 'receipts', 'purchases', 'inventory')", name="valid_report_type"),
        CheckConstraint("source_row_number > 0", name="positive_source_row"),
        Index("ix_reporting_facts_company_fy_type_date", "company_id", "financial_year_id", "report_type", "business_date"),
        Index("ix_reporting_facts_source_import_fk", "source_import_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    company_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False)
    financial_year_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    source_import_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("imports.id", ondelete="RESTRICT"), nullable=False)
    report_type: Mapped[str] = mapped_column(String(50), nullable=False)
    business_key: Mapped[str] = mapped_column(String(200), nullable=False)
    business_date: Mapped[date | None] = mapped_column(Date)
    normalized_data: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False)
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
