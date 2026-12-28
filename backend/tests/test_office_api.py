"""PostgreSQL integration tests for company-scoped office workflows."""
import os
import uuid

import pytest

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
TEST_DATABASE_ADMIN_URL = os.getenv("TEST_DATABASE_ADMIN_URL", TEST_DATABASE_URL)
if not TEST_DATABASE_URL:
    pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL office API tests.", allow_module_level=True)

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.database import get_db
from app.models import AuditEvent, Company, Customer, FinancialYear, ImportBatch, ImportRow, Membership, ReportingFact, StaffProfile, Task, User
from app.security import hash_password

engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
admin_engine = create_engine(TEST_DATABASE_ADMIN_URL, pool_pre_ping=True)
TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
TABLES = (
    "user_sessions", "auth_rate_limits", "reporting_facts", "expenses", "reminder_drafts", "tasks", "audit_events", "import_rows",
    "imports", "customers", "financial_years", "staff_profiles", "memberships",
    "users", "companies",
)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def clean_database():
    with admin_engine.begin() as connection:
        connection.execute(text("TRUNCATE TABLE " + ", ".join(f'"{t}"' for t in TABLES) + " RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
def account():
    company = Company(name="LifeCare Test", slug="lifecare-office-test", is_active=True)
    owner = User(
        email_normalized="owner.office@example.test",
        password_hash=hash_password("Test-Owner-Password-2026!"),
        display_name="Office Owner",
        is_active=True,
        is_owner=True,
    )
    with TestingSession() as db:
        db.add_all([company, owner])
        db.flush()
        membership = Membership(user_id=owner.id, company_id=company.id, role="owner", is_active=True)
        db.add(membership)
        db.commit()
        return {"company_id": company.id, "email": owner.email_normalized, "password": "Test-Owner-Password-2026!"}


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def sign_in(client, email, password):
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    token = client.cookies.get("lifecare_csrf")
    if token:
        client.headers.update({"X-CSRF-Token": token})
    return response


def csrf(client):
    value = client.cookies.get("lifecare_csrf")
    assert value
    return {"X-CSRF-Token": value}


def test_owner_assigns_task_and_staff_can_update_only_own_status(client, account):
    assert sign_in(client, account["email"], account["password"]).status_code == 200
    provisioned = client.post("/api/v1/auth/users", json={
        "email": "employee.office@example.test",
        "display_name": "Office Staff",
        "initial_password": "Staff-Initial-Password-2026!",
        "role": "staff",
        "employee_code": "LC-OFF-01",
        "designation": "Office Assistant",
    })
    assert provisioned.status_code == 201
    staff_id = provisioned.json()["staff_profile_id"]

    created = client.post("/api/v1/office/tasks", json={
        "title": "Call customer for invoice confirmation",
        "description": "Confirm receipt of the latest invoice.",
        "assigned_staff_profile_id": staff_id,
        "due_date": "2027-01-05",
    })
    assert created.status_code == 201
    task_id = created.json()["id"]
    assert created.json()["status"] == "open"
    assert created.json()["assigned_staff_name"] == "Office Staff"
    owner_summary = client.get("/api/v1/office/summary")
    assert owner_summary.status_code == 200
    assert owner_summary.json()["visible_staff"] == 1
    assert owner_summary.json()["open_tasks"] == 1
    activity = client.get("/api/v1/office/activity")
    assert activity.status_code == 200
    assert activity.json()[0]["action"] == "task.created"

    assert sign_in(client, "employee.office@example.test", "Staff-Initial-Password-2026!").status_code == 200
    staff_list = client.get("/api/v1/office/staff")
    assert staff_list.status_code == 200
    assert len(staff_list.json()) == 1
    tasks = client.get("/api/v1/office/tasks")
    assert tasks.status_code == 200
    assert [task["id"] for task in tasks.json()] == [task_id]

    changed = client.patch(f"/api/v1/office/tasks/{task_id}", json={"status": "in_progress"})
    assert changed.status_code == 200
    assert changed.json()["status"] == "in_progress"
    staff_summary = client.get("/api/v1/office/summary")
    assert staff_summary.status_code == 200
    assert staff_summary.json()["in_progress_tasks"] == 1
    assert client.get("/api/v1/office/activity").status_code == 403

    forbidden_edit = client.patch(f"/api/v1/office/tasks/{task_id}", json={"title": "Change the task"})
    assert forbidden_edit.status_code == 403


def test_staff_cannot_create_task_and_unknown_company_task_is_hidden(client, account):
    assert sign_in(client, account["email"], account["password"]).status_code == 200
    provisioned = client.post("/api/v1/auth/users", json={
        "email": "employee2.office@example.test",
        "display_name": "Second Staff",
        "initial_password": "Staff-Initial-Password-2026!",
        "role": "staff",
        "employee_code": "LC-OFF-02",
        "designation": "Office Assistant",
    })
    assert provisioned.status_code == 201
    assert sign_in(client, "employee2.office@example.test", "Staff-Initial-Password-2026!").status_code == 200
    denied = client.post("/api/v1/office/tasks", json={"title": "Unapproved task"})
    assert denied.status_code == 403
    hidden = client.patch(f"/api/v1/office/tasks/{uuid.uuid4()}", json={"status": "done"})
    assert hidden.status_code == 404



def test_staff_expense_submission_and_manager_approval_are_audited(client, account):
    assert sign_in(client, account["email"], account["password"]).status_code == 200
    provisioned = client.post("/api/v1/auth/users", json={
        "email": "expense.staff@example.test",
        "display_name": "Expense Staff",
        "initial_password": "Staff-Initial-Password-2026!",
        "role": "staff",
        "employee_code": "LC-EXP-01",
        "designation": "Field Assistant",
    })
    assert provisioned.status_code == 201

    assert sign_in(client, "expense.staff@example.test", "Staff-Initial-Password-2026!").status_code == 200
    submitted = client.post("/api/v1/office/expenses", json={
        "category": "travel",
        "description": "Local hospital visit travel",
        "amount": "1250.50",
        "expense_date": "2026-12-27",
    })
    assert submitted.status_code == 201, submitted.text
    expense_id = submitted.json()["id"]
    assert submitted.json()["amount"] == "1250.50"
    assert submitted.json()["status"] == "submitted"

    # A staff member cannot review/approve expenses.
    assert client.post(
        f"/api/v1/office/expenses/{expense_id}/decision",
        json={"decision": "approve"},
    ).status_code == 403

    assert sign_in(client, account["email"], account["password"]).status_code == 200
    manager_list = client.get("/api/v1/office/expenses")
    assert manager_list.status_code == 200
    assert len(manager_list.json()) == 1

    approved = client.post(
        f"/api/v1/office/expenses/{expense_id}/decision",
        json={"decision": "approve", "note": "Receipt checked"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert approved.json()["approved_by_user_id"]

    activity = client.get("/api/v1/office/activity")
    assert activity.status_code == 200
    actions = [item["action"] for item in activity.json()]
    assert "expense.submitted" in actions
    assert "expense.approved" in actions


def test_submitter_cannot_approve_their_own_expense(client, account):
    assert sign_in(client, account["email"], account["password"]).status_code == 200
    submitted = client.post("/api/v1/office/expenses", json={
        "category": "office_supplies",
        "description": "Printer paper and stationery",
        "amount": "500.00",
        "expense_date": "2026-12-27",
    })
    assert submitted.status_code == 201, submitted.text
    decision = client.post(
        f"/api/v1/office/expenses/{submitted.json()['id']}/decision",
        json={"decision": "approve"},
    )
    assert decision.status_code == 403



def _create_financial_year(account):
    fy = FinancialYear(
        company_id=account["company_id"],
        label="2026-27",
        start_date=__import__("datetime").date(2026, 4, 1),
        end_date=__import__("datetime").date(2027, 3, 31),
        is_closed=False,
    )
    with TestingSession() as db:
        db.info["company_id"] = str(account["company_id"])
        db.add(fy)
        db.commit()
        return fy.id


def test_csv_import_requires_mapping_validates_and_waits_for_owner_acceptance(client, account):
    assert sign_in(client, account["email"], account["password"]).status_code == 200
    fy_id = _create_financial_year(account)
    csv_bytes = (
        "Voucher No,Voucher Date,Ledger Code,Net Total,Pending Amount\n"
        "INV-001,2026-12-01,CUST-01,12500.00,2500.00\n"
        "INV-002,2026-12-02,CUST-02,8500.00,0.00\n"
    ).encode()
    mapping = {
        "invoice_number": "Voucher No",
        "invoice_date": "Voucher Date",
        "customer_code": "Ledger Code",
        "total_amount": "Net Total",
        "outstanding_amount": "Pending Amount",
    }
    uploaded = client.post(
        "/api/v1/imports/upload",
        data={
            "report_type": "sales_invoices",
            "financial_year_id": str(fy_id),
            "column_mapping": __import__("json").dumps(mapping),
        },
        files={"file": ("sales-export.csv", csv_bytes, "text/csv")},
    )
    assert uploaded.status_code == 201, uploaded.text
    batch = uploaded.json()
    assert batch["status"] == "validated"
    assert batch["row_count"] == 2
    assert batch["validation_summary"]["valid_rows"] == 2
    assert batch["file_sha256"]
    assert "file_content" not in batch

    detail = client.get(f"/api/v1/imports/{batch['id']}")
    assert detail.status_code == 200
    assert len(detail.json()["preview_rows"]) == 2
    assert detail.json()["preview_rows"][0]["data"]["total_amount"] == "12500.00"

    duplicate = client.post(
        "/api/v1/imports/upload",
        data={
            "report_type": "sales_invoices",
            "financial_year_id": str(fy_id),
            "column_mapping": __import__("json").dumps(mapping),
        },
        files={"file": ("sales-export.csv", csv_bytes, "text/csv")},
    )
    assert duplicate.status_code == 409

    accepted = client.post(f"/api/v1/imports/{batch['id']}/accept")
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "accepted"
    assert accepted.json()["accepted_by_user_id"]
    activity = client.get("/api/v1/office/activity")
    assert activity.status_code == 200
    assert "import.validated" in [item["action"] for item in activity.json()]
    assert "import.accepted" in [item["action"] for item in activity.json()]

    with TestingSession() as db:
        db.info["company_id"] = str(account["company_id"])
        stored_batch = db.get(ImportBatch, __import__("uuid").UUID(batch["id"]))
        assert stored_batch.status == "accepted"
        assert db.query(ImportRow).filter(ImportRow.import_id == stored_batch.id).count() == 2


def test_csv_import_invalid_rows_fail_closed_and_owner_can_reject(client, account):
    assert sign_in(client, account["email"], account["password"]).status_code == 200
    fy_id = _create_financial_year(account)
    csv_bytes = (
        "Invoice,Date,Customer,Total,Outstanding\n"
        "INV-001,2026-12-01,CUST-01,100.00,150.00\n"
    ).encode()
    mapping = {
        "invoice_number": "Invoice",
        "invoice_date": "Date",
        "customer_code": "Customer",
        "total_amount": "Total",
        "outstanding_amount": "Outstanding",
    }
    response = client.post(
        "/api/v1/imports/upload",
        data={
            "report_type": "sales_invoices",
            "financial_year_id": str(fy_id),
            "column_mapping": __import__("json").dumps(mapping),
        },
        files={"file": ("bad.csv", csv_bytes, "text/csv")},
    )
    assert response.status_code == 201, response.text
    batch = response.json()
    assert batch["status"] == "failed"
    assert batch["validation_summary"]["error_count"] == 1
    assert batch["validation_summary"]["errors"][0]["code"] == "exceeds_invoice_total"
    assert client.get(f"/api/v1/imports/{batch['id']}").json()["preview_rows"] == []
    rejected = client.post(f"/api/v1/imports/{batch['id']}/reject")
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"


def test_cookie_authenticated_mutations_require_csrf(client, account):
    assert sign_in(client, account["email"], account["password"]).status_code == 200
    client.headers.pop("X-CSRF-Token", None)
    response = client.post("/api/v1/office/tasks", json={"title": "Should be blocked"})
    assert response.status_code == 403
    assert response.json()["detail"] == "CSRF validation failed."



def test_owner_can_create_only_valid_april_to_march_financial_year(client, account):
    assert sign_in(client, account["email"], account["password"]).status_code == 200
    created = client.post("/api/v1/imports/financial-years", json={"label": "2026-27"})
    assert created.status_code == 201, created.text
    assert created.json()["start_date"] == "2026-04-01"
    assert created.json()["end_date"] == "2027-03-31"
    duplicate = client.post("/api/v1/imports/financial-years", json={"label": "2026-27"})
    assert duplicate.status_code == 409
    malformed = client.post("/api/v1/imports/financial-years", json={"label": "2026-28"})
    assert malformed.status_code == 422



def test_postgres_rls_isolates_company_rows_even_without_query_filters(account):
    from sqlalchemy import select
    from app.models import Company

    other_company = Company(name="Other Company", slug="other-company-test", is_active=True)
    with TestingSession() as db:
        db.add(other_company)
        db.commit()
        other_company_id = other_company.id

    with TestingSession() as db:
        db.info["company_id"] = str(account["company_id"])
        owner = db.execute(
            select(User).where(User.email_normalized == account["email"])
        ).scalar_one()
        db.add(Task(
            company_id=account["company_id"],
            title="LifeCare private task",
            created_by_user_id=owner.id,
            status="open",
        ))
        db.commit()

    with TestingSession() as db:
        db.info["company_id"] = str(other_company_id)
        owner = db.execute(
            select(User).where(User.email_normalized == account["email"])
        ).scalar_one()
        db.add(Task(
            company_id=other_company_id,
            title="Other company task",
            created_by_user_id=owner.id,
            status="open",
        ))
        db.commit()

    with TestingSession() as db:
        db.info["company_id"] = str(account["company_id"])
        visible = db.scalars(select(Task)).all()
        assert [task.title for task in visible] == ["LifeCare private task"]

    with TestingSession() as db:
        # A session without tenant context must not see tenant-scoped rows.
        assert db.scalars(select(Task)).all() == []



def test_customer_phone_is_encrypted_at_rest_and_available_to_authorized_staff(client, account):
    assert sign_in(client, account["email"], account["password"]).status_code == 200
    created = client.post("/api/v1/customers", json={
        "customer_code": "CUST-ENC-01",
        "name": "Madurai General Hospital",
        "phone": "+91 98765-43210",
    })
    assert created.status_code == 201, created.text
    customer = created.json()
    assert customer["phone"] == "+919876543210"

    with TestingSession() as db:
        db.info["company_id"] = str(account["company_id"])
        stored = db.query(Customer).filter(Customer.id == __import__("uuid").UUID(customer["id"])).one()
        assert stored.phone_ciphertext
        assert stored.phone_key_version == "test-v1"
        assert b"9876543210" not in stored.phone_ciphertext

    provisioned = client.post("/api/v1/auth/users", json={
        "email": "customer.staff@example.test",
        "display_name": "Customer Staff",
        "initial_password": "Staff-Initial-Password-2026!",
        "role": "staff",
        "employee_code": "LC-CUST-01",
        "designation": "Office Assistant",
    })
    assert provisioned.status_code == 201
    assert sign_in(client, "customer.staff@example.test", "Staff-Initial-Password-2026!").status_code == 200

    visible = client.get("/api/v1/customers")
    assert visible.status_code == 200
    assert visible.json()[0]["phone"] == "+919876543210"
    assert client.get("/api/v1/reports/overview").status_code == 403
    assert client.get("/api/v1/imports").status_code == 403
    assert client.post("/api/v1/customers", json={
        "customer_code": "CUST-STAFF-01",
        "name": "Unauthorized Customer",
    }).status_code == 403


def test_customer_phone_can_be_rotated_or_cleared_without_plaintext_storage(client, account):
    assert sign_in(client, account["email"], account["password"]).status_code == 200
    created = client.post("/api/v1/customers", json={
        "customer_code": "CUST-ENC-02",
        "name": "Central Diagnostics",
        "phone": "9876543210",
    })
    assert created.status_code == 201, created.text
    customer_id = created.json()["id"]
    updated = client.patch(f"/api/v1/customers/{customer_id}", json={"phone": "+919876500001"})
    assert updated.status_code == 200
    assert updated.json()["phone"] == "+919876500001"
    cleared = client.patch(f"/api/v1/customers/{customer_id}", json={"phone": None})
    assert cleared.status_code == 200
    assert cleared.json()["phone"] is None
    duplicate = client.post("/api/v1/customers", json={
        "customer_code": "CUST-ENC-02",
        "name": "Duplicate Code",
    })
    assert duplicate.status_code == 409
    invalid = client.post("/api/v1/customers", json={
        "customer_code": "CUST-BAD",
        "name": "Invalid Phone",
        "phone": "not-a-phone",
    })
    assert invalid.status_code == 422



def test_accepted_sales_import_promotes_idempotent_reporting_facts_and_reports(client, account):
    assert sign_in(client, account["email"], account["password"]).status_code == 200
    fy_id = _create_financial_year(account)
    mapping = {
        "invoice_number": "Invoice",
        "invoice_date": "Date",
        "customer_code": "Party Code",
        "total_amount": "Total",
        "outstanding_amount": "Balance",
        "customer_name": "Party Name",
        "due_date": "Due",
    }
    first_csv = (
        "Invoice,Date,Party Code,Total,Balance,Party Name,Due\n"
        "INV-101,2026-12-01,C-01,12500.00,2500.00,Hospital One,2026-12-20\n"
        "INV-102,2026-12-02,C-02,8500.00,0.00,Hospital Two,2026-12-22\n"
    ).encode()
    first = client.post(
        "/api/v1/imports/upload",
        data={"report_type": "sales_invoices", "financial_year_id": str(fy_id),
              "column_mapping": __import__("json").dumps(mapping)},
        files={"file": ("sales-dec.csv", first_csv, "text/csv")},
    )
    assert first.status_code == 201, first.text
    accepted = client.post(f"/api/v1/imports/{first.json()['id']}/accept")
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["reconciliation_status"] == "pending"
    reconciled = client.post("/api/v1/imports/" + first.json()["id"] + "/reconcile", json={"control_row_count": 2, "control_total": "21000.00"})
    assert reconciled.status_code == 200, reconciled.text
    assert reconciled.json()["reconciliation_status"] == "matched"
    assert reconciled.json()["promoted_count"] == 2

    overview = client.get(f"/api/v1/reports/overview?financial_year_id={fy_id}")
    assert overview.status_code == 200, overview.text
    assert overview.json()["sales_total"] == "21000.00"
    assert overview.json()["outstanding_total"] == "2500.00"
    assert overview.json()["sales_invoice_count"] == 2
    assert overview.json()["unique_customers"] == 2

    sales = client.get(f"/api/v1/reports/sales?financial_year_id={fy_id}")
    assert sales.status_code == 200
    assert sales.json()["invoice_count"] == 2
    assert len(sales.json()["top_customers"]) == 2

    receivables = client.get(f"/api/v1/reports/receivables?financial_year_id={fy_id}")
    assert receivables.status_code == 200
    assert receivables.json()["open_invoice_count"] == 1
    assert receivables.json()["rows"][0]["outstanding_amount"] == "2500.00"

    updated_csv = (
        "Invoice,Date,Party Code,Total,Balance,Party Name,Due\n"
        "INV-101,2026-12-01,C-01,13000.00,1000.00,Hospital One,2026-12-20\n"
    ).encode()
    second = client.post(
        "/api/v1/imports/upload",
        data={"report_type": "sales_invoices", "financial_year_id": str(fy_id),
              "column_mapping": __import__("json").dumps(mapping)},
        files={"file": ("sales-update.csv", updated_csv, "text/csv")},
    )
    assert second.status_code == 201, second.text
    second_accept = client.post(f"/api/v1/imports/{second.json()['id']}/accept")
    assert second_accept.status_code == 200
    second_reconciled = client.post("/api/v1/imports/" + second.json()["id"] + "/reconcile", json={"control_row_count": 1, "control_total": "13000.00"})
    assert second_reconciled.status_code == 200, second_reconciled.text
    assert second_reconciled.json()["promoted_count"] == 1

    overview_after = client.get(f"/api/v1/reports/overview?financial_year_id={fy_id}")
    assert overview_after.json()["sales_total"] == "21500.00"
    assert overview_after.json()["outstanding_total"] == "1000.00"

    with TestingSession() as db:
        db.info["company_id"] = str(account["company_id"])
        count = db.query(ReportingFact).filter(
            ReportingFact.company_id == account["company_id"],
            ReportingFact.financial_year_id == fy_id,
            ReportingFact.report_type == "sales_invoices",
        ).count()
        assert count == 2


def test_inventory_import_requires_snapshot_date_and_reports_latest_snapshot(client, account):
    assert sign_in(client, account["email"], account["password"]).status_code == 200
    fy_id = _create_financial_year(account)
    mapping = {
        "item_code": "Code", "item_name": "Item", "quantity": "Qty",
        "unit": "Unit", "rate": "Rate", "as_of_date": "Snapshot Date",
        "stock_value": "Value",
    }
    csv_bytes = (
        "Code,Item,Qty,Unit,Rate,Snapshot Date,Value\n"
        "ST-01,Gloves,100,boxes,120.00,2026-12-20,12000.00\n"
        "ST-02,Syringes,50,boxes,80.00,2026-12-20,4000.00\n"
    ).encode()
    uploaded = client.post(
        "/api/v1/imports/upload",
        data={"report_type": "inventory", "financial_year_id": str(fy_id),
              "column_mapping": __import__("json").dumps(mapping)},
        files={"file": ("stock.csv", csv_bytes, "text/csv")},
    )
    assert uploaded.status_code == 201, uploaded.text
    assert uploaded.json()["status"] == "validated"
    accepted = client.post("/api/v1/imports/" + uploaded.json()["id"] + "/accept")
    assert accepted.status_code == 200
    reconciled = client.post("/api/v1/imports/" + uploaded.json()["id"] + "/reconcile", json={"control_row_count": 2, "control_total": "16000.00"})
    assert reconciled.status_code == 200, reconciled.text
    inventory = client.get(f"/api/v1/reports/inventory?financial_year_id={fy_id}")
    assert inventory.status_code == 200
    assert inventory.json()["as_of_date"] == "2026-12-20"
    assert inventory.json()["item_count"] == 2
    assert inventory.json()["inventory_value"] == "16000.00"


def test_import_rejects_duplicate_business_keys_within_a_csv(client, account):
    assert sign_in(client, account["email"], account["password"]).status_code == 200
    fy_id = _create_financial_year(account)
    mapping = {
        "invoice_number": "Invoice", "invoice_date": "Date", "customer_code": "Party",
        "total_amount": "Total", "outstanding_amount": "Balance",
    }
    csv_bytes = (
        "Invoice,Date,Party,Total,Balance\n"
        "INV-DUP,2026-12-01,C-01,100.00,0.00\n"
        "INV-DUP,2026-12-02,C-02,200.00,0.00\n"
    ).encode()
    response = client.post(
        "/api/v1/imports/upload",
        data={"report_type": "sales_invoices", "financial_year_id": str(fy_id),
              "column_mapping": __import__("json").dumps(mapping)},
        files={"file": ("duplicates.csv", csv_bytes, "text/csv")},
    )
    assert response.status_code == 201
    assert response.json()["status"] == "failed"
    assert response.json()["validation_summary"]["errors"][0]["code"] == "duplicate_business_key_in_file"


def test_mismatched_tally_control_total_does_not_promote_reporting_facts(client, account):
    assert sign_in(client, account["email"], account["password"]).status_code == 200
    fy_id = _create_financial_year(account)
    mapping = {
        "invoice_number": "Invoice", "invoice_date": "Date", "customer_code": "Party",
        "total_amount": "Total", "outstanding_amount": "Balance",
    }
    csv_bytes = (
        "Invoice,Date,Party,Total,Balance\n"
        "INV-MISMATCH,2026-12-01,C-01,1000.00,0.00\n"
    ).encode()
    uploaded = client.post(
        "/api/v1/imports/upload",
        data={"report_type": "sales_invoices", "financial_year_id": str(fy_id),
              "column_mapping": __import__("json").dumps(mapping)},
        files={"file": ("mismatch.csv", csv_bytes, "text/csv")},
    )
    assert uploaded.status_code == 201
    batch_id = uploaded.json()["id"]
    assert client.post("/api/v1/imports/" + batch_id + "/accept").status_code == 200
    mismatch = client.post("/api/v1/imports/" + batch_id + "/reconcile", json={
        "control_row_count": 1, "control_total": "999.00",
    })
    assert mismatch.status_code == 200
    assert mismatch.json()["reconciliation_status"] == "mismatch"
    overview = client.get("/api/v1/reports/overview?financial_year_id=" + str(fy_id))
    assert overview.status_code == 200
    assert overview.json()["sales_invoice_count"] == 0

    matched = client.post("/api/v1/imports/" + batch_id + "/reconcile", json={
        "control_row_count": 1, "control_total": "1000.00",
    })
    assert matched.status_code == 200
    assert matched.json()["reconciliation_status"] == "matched"
    assert matched.json()["promoted_count"] == 1


def test_failed_import_can_be_retried_with_corrected_column_mapping(client, account):
    assert sign_in(client, account["email"], account["password"]).status_code == 200
    fy_id = _create_financial_year(account)
    csv_bytes = (
        "Invoice,Date,Party,Total,Balance\n"
        "INV-RETRY,2026-12-01,C-01,500.00,0.00\n"
    ).encode()
    base_data = {"report_type": "sales_invoices", "financial_year_id": str(fy_id)}
    wrong_mapping = {
        "invoice_number": "Wrong Header", "invoice_date": "Date", "customer_code": "Party",
        "total_amount": "Total", "outstanding_amount": "Balance",
    }
    failed = client.post(
        "/api/v1/imports/upload",
        data={**base_data, "column_mapping": __import__("json").dumps(wrong_mapping)},
        files={"file": ("retry.csv", csv_bytes, "text/csv")},
    )
    assert failed.status_code == 201
    assert failed.json()["status"] == "failed"

    correct_mapping = {
        "invoice_number": "Invoice", "invoice_date": "Date", "customer_code": "Party",
        "total_amount": "Total", "outstanding_amount": "Balance",
    }
    retried = client.post(
        "/api/v1/imports/upload",
        data={**base_data, "column_mapping": __import__("json").dumps(correct_mapping)},
        files={"file": ("retry.csv", csv_bytes, "text/csv")},
    )
    assert retried.status_code == 201, retried.text
    assert retried.json()["id"] == failed.json()["id"]
    assert retried.json()["status"] == "validated"



def test_audit_events_are_append_only_in_postgres(client, account):
    assert sign_in(client, account["email"], account["password"]).status_code == 200
    created = client.post("/api/v1/office/tasks", json={"title": "Immutable audit test"})
    assert created.status_code == 201, created.text
    with TestingSession() as db:
        db.info["company_id"] = str(account["company_id"])
        event = db.scalar(select(AuditEvent).where(
            AuditEvent.company_id == account["company_id"],
            AuditEvent.resource_type == "task",
        ).order_by(AuditEvent.created_at.desc()))
        assert event is not None
        event_id = event.id
        with pytest.raises(DBAPIError):
            db.execute(update(AuditEvent).where(AuditEvent.id == event_id).values(action="tampered"))
            db.commit()
        db.rollback()
        with pytest.raises(DBAPIError):
            db.execute(delete(AuditEvent).where(AuditEvent.id == event_id))
            db.commit()
        db.rollback()
        assert db.scalar(select(AuditEvent.id).where(AuditEvent.id == event_id)) == event_id


def test_staff_offboarding_revokes_sessions_and_can_be_reactivated(client, account):
    assert sign_in(client, account["email"], account["password"]).status_code == 200
    provisioned = client.post("/api/v1/auth/users", json={
        "email": "offboard.staff@example.test",
        "display_name": "Offboard Staff",
        "initial_password": "Staff-Initial-Password-2026!",
        "role": "staff",
        "employee_code": "LC-OFF-01",
        "designation": "Office Assistant",
    })
    assert provisioned.status_code == 201, provisioned.text
    user_id = provisioned.json()["user_id"]

    with TestClient(app) as staff_client:
        assert sign_in(staff_client, "offboard.staff@example.test", "Staff-Initial-Password-2026!").status_code == 200
        assert staff_client.get("/api/v1/auth/me").status_code == 200

        deactivated = client.patch(
            f"/api/v1/auth/users/{user_id}/status",
            json={"is_active": False},
        )
        assert deactivated.status_code == 200, deactivated.text
        assert deactivated.json()["revoked_sessions"] >= 1
        assert staff_client.get("/api/v1/auth/me").status_code == 401

        all_staff = client.get("/api/v1/office/staff?include_inactive=true")
        assert all_staff.status_code == 200
        inactive = next(row for row in all_staff.json() if row["user_id"] == user_id)
        assert inactive["is_active"] is False

        reactivated = client.patch(
            f"/api/v1/auth/users/{user_id}/status",
            json={"is_active": True},
            headers=csrf(client),
        )
        assert reactivated.status_code == 200
        assert reactivated.json()["is_active"] is True
        assert sign_in(staff_client, "offboard.staff@example.test", "Staff-Initial-Password-2026!").status_code == 200

    owner_id = client.get("/api/v1/auth/me").json()["id"]
    self_deactivation = client.patch(
        f"/api/v1/auth/users/{owner_id}/status",
        json={"is_active": False},
        headers=csrf(client),
    )
    assert self_deactivation.status_code == 409


def test_global_csrf_middleware_protects_all_cookie_mutations(client, account):
    assert sign_in(client, account["email"], account["password"]).status_code == 200
    token = client.cookies.get("lifecare_csrf")
    client.headers.pop("X-CSRF-Token", None)
    blocked = client.post("/api/v1/office/tasks", json={"title": "CSRF blocked task"})
    assert blocked.status_code == 403
    allowed = client.post(
        "/api/v1/office/tasks",
        json={"title": "CSRF protected task"},
        headers={"X-CSRF-Token": token},
    )
    assert allowed.status_code == 201, allowed.text


def test_supabase_global_auth_tables_and_forced_tenant_rls_are_configured(client):
    global_tables = {
        "companies", "users", "memberships", "user_sessions",
        "auth_rate_limits", "alembic_version",
    }
    tenant_tables = {
        "staff_profiles", "customers", "financial_years", "imports",
        "import_rows", "audit_events", "tasks", "reminder_drafts",
        "expenses", "reporting_facts",
    }
    with TestingSession() as db:
        rows = db.execute(text("""
            SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relkind = 'r'
        """)).all()
        state = {name: (enabled, forced) for name, enabled, forced in rows}
        assert global_tables.issubset(state)
        assert tenant_tables.issubset(state)
        assert all(state[name] == (True, False) for name in global_tables)
        assert all(state[name] == (True, True) for name in tenant_tables)

        policies = db.execute(text("""
            SELECT tablename, qual, with_check
            FROM pg_policies
            WHERE schemaname = 'public'
        """)).all()
        tenant_policies = {name: (qual or "", check or "") for name, qual, check in policies}
        for table in global_tables - {"alembic_version"}:
            assert any(name == table and "current_user" in (qual or "").lower()
                       for name, qual, check in policies)
        for table in tenant_tables - {"import_rows"}:
            assert table in tenant_policies
            qual, check = tenant_policies[table]
            assert "select current_setting" in qual.lower()
            assert "select current_setting" in check.lower()

        import_rows_policy = tenant_policies["import_rows"]
        assert "select current_setting" in import_rows_policy[0].lower()
        assert "select current_setting" in import_rows_policy[1].lower()
