"""PostgreSQL integration tests for company-scoped office workflows."""
import os
import uuid

import pytest

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL office API tests.", allow_module_level=True)

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.database import get_db
from app.models import Company, Membership, StaffProfile, Task, User
from app.security import hash_password

engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
TABLES = (
    "user_sessions", "expenses", "reminder_drafts", "tasks", "audit_events", "import_rows",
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
    with engine.begin() as connection:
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
