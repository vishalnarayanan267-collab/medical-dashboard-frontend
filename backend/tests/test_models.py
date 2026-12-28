from sqlalchemy import ForeignKeyConstraint
from app.models import AuthRateLimit, Base, Company, Customer, FinancialYear, ImportBatch, Membership, ReportingFact, StaffProfile, User, UserSession


def test_core_company_scoped_tables_exist():
    expected = {"companies", "users", "memberships", "staff_profiles", "financial_years",
                "customers", "imports", "import_rows", "reporting_facts", "auth_rate_limits", "audit_events", "tasks", "reminder_drafts", "user_sessions"}
    assert expected.issubset(set(Base.metadata.tables))


def test_staff_accounts_are_individual_and_linked_to_profiles():
    assert "email_normalized" in User.__table__.columns
    assert "password_hash" in User.__table__.columns
    assert "user_id" in StaffProfile.__table__.columns
    assert any(c.name == "uq_staff_profiles_user_id" for c in StaffProfile.__table__.constraints)


def test_customer_phone_is_not_stored_as_plaintext_column():
    columns = Customer.__table__.columns
    assert "phone_ciphertext" in columns
    assert "phone_number" not in columns
    assert "phone_key_version" in columns


def test_import_cannot_reference_a_financial_year_from_another_company():
    constraints = [c for c in ImportBatch.__table__.constraints if isinstance(c, ForeignKeyConstraint)]
    assert any(tuple(col.name for col in c.columns) == ("company_id", "financial_year_id") for c in constraints)


def test_staff_profile_has_company_scoped_composite_key():
    from sqlalchemy import UniqueConstraint
    constraints = [c for c in StaffProfile.__table__.constraints if isinstance(c, UniqueConstraint)]
    assert any(tuple(col.name for col in c.columns) == ("company_id", "id") for c in constraints)


def test_staff_roles_are_constrained():
    role_check = next(c for c in Membership.__table__.constraints if getattr(c, "name", None) == "ck_memberships_valid_role")
    assert "owner" in str(role_check.sqltext)
    assert "staff" in str(role_check.sqltext)


def test_financial_year_dates_are_explicit():
    assert "start_date" in FinancialYear.__table__.columns
    assert "end_date" in FinancialYear.__table__.columns


def test_user_sessions_store_refresh_hashes_and_revocation_state():
    columns = UserSession.__table__.columns
    assert "refresh_token_hash" in columns
    assert "revoked_at" in columns
    assert "expires_at" in columns
    assert "refresh_token" not in columns



def test_reporting_facts_are_company_and_financial_year_scoped():
    constraints = [c for c in ReportingFact.__table__.constraints if isinstance(c, ForeignKeyConstraint)]
    assert any(tuple(col.name for col in c.columns) == ("company_id", "financial_year_id") for c in constraints)
    assert "normalized_data" in ReportingFact.__table__.columns
    assert "source_import_id" in ReportingFact.__table__.columns
    assert "key_hash" in AuthRateLimit.__table__.columns


def test_foreign_key_columns_have_covering_indexes():
    expected = {
        "ix_expenses_company_staff_fk",
        "ix_expenses_submitted_by_user",
        "ix_expenses_approved_by_user",
        "ix_imports_company_finyear_fk",
        "ix_imports_uploaded_by_user",
        "ix_imports_accepted_by_user",
        "ix_imports_reconciled_by_user",
        "ix_reminders_company_customer_fk",
        "ix_reminders_created_by_user",
        "ix_reminders_approved_by_user",
        "ix_reporting_facts_source_import_fk",
        "ix_tasks_company_assignee_fk",
        "ix_tasks_created_by_user",
        "ix_user_sessions_user_company_fk",
        "ix_user_sessions_company_membership_fk",
    }
    actual = {
        index.name
        for table in Base.metadata.tables.values()
        for index in table.indexes
    }
    assert expected.issubset(actual)
