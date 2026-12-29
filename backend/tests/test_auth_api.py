"""PostgreSQL-backed authentication API integration tests.

These tests run only when TEST_DATABASE_URL points at a disposable database.
CI creates an isolated PostgreSQL service and applies Alembic migrations first.
Never point TEST_DATABASE_URL at a production or real-business database.
"""
import os
import uuid

import pytest

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
TEST_DATABASE_ADMIN_URL = os.getenv("TEST_DATABASE_ADMIN_URL", TEST_DATABASE_URL)
if not TEST_DATABASE_URL:
    pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL API integration tests.", allow_module_level=True)

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.database import get_db
from app.models import AuthRateLimit, Company, Membership, StaffProfile, User
from app.security import hash_password

engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
admin_engine = create_engine(TEST_DATABASE_ADMIN_URL, pool_pre_ping=True)
TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

TABLES = (
    "user_sessions",
    "auth_rate_limits",
    "reporting_facts",
    "expenses",
    "reminder_drafts",
    "tasks",
    "audit_events",
    "import_rows",
    "imports",
    "customers",
    "financial_years",
    "staff_profiles",
    "memberships",
    "users",
    "companies",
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
    # A disposable CI database is used; TRUNCATE CASCADE prevents state leaking
    # between API tests while retaining the schema installed by Alembic.
    table_sql = ", ".join(f'"{name}"' for name in TABLES)
    with admin_engine.begin() as connection:
        connection.execute(text(f"TRUNCATE TABLE {table_sql} RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
def owner_account():
    company = Company(name="LifeCare Test", slug="lifecare-test", is_active=True)
    user = User(
        email_normalized="owner@example.test",
        password_hash=hash_password("Test-Owner-Password-2026!"),
        display_name="Test Owner",
        is_active=True,
        is_owner=True,
    )
    with TestingSession() as db:
        db.add_all([company, user])
        db.flush()
        membership = Membership(
            user_id=user.id,
            company_id=company.id,
            role="owner",
            is_active=True,
        )
        db.add(membership)
        db.commit()
        return {
            "company_id": company.id,
            "user_id": user.id,
            "email": user.email_normalized,
            "password": "Test-Owner-Password-2026!",
        }


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def login(client, account):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": account["email"], "password": account["password"]},
    )
    token = client.cookies.get("lifecare_csrf")
    if token:
        client.headers.update({"X-CSRF-Token": token})
    return response


def csrf_header(client):
    token = client.cookies.get("lifecare_csrf")
    assert token, "The login flow must issue a readable CSRF cookie."
    return {"X-CSRF-Token": token}


def test_login_rejects_wrong_password_and_unknown_user(client, owner_account):
    wrong_password = client.post(
        "/api/v1/auth/login",
        json={"email": owner_account["email"], "password": "incorrect-password"},
    )
    unknown_user = client.post(
        "/api/v1/auth/login",
        json={"email": "unknown@example.test", "password": "incorrect-password"},
    )
    assert wrong_password.status_code == 401
    assert unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json()


def test_login_sets_http_only_session_cookies_and_me_returns_identity(client, owner_account):
    response = login(client, owner_account)
    assert response.status_code == 200
    assert response.json()["authenticated"] is True
    set_cookies = response.headers.get_list("set-cookie")
    access_cookie = next(value.lower() for value in set_cookies if value.startswith("lifecare_access="))
    refresh_cookie = next(value.lower() for value in set_cookies if value.startswith("lifecare_refresh="))
    csrf_cookie = next(value.lower() for value in set_cookies if value.startswith("lifecare_csrf="))
    assert "httponly" in access_cookie
    assert "httponly" in refresh_cookie
    assert "; path=/api/v1/auth" in refresh_cookie
    assert "; path=/;" in csrf_cookie
    assert "httponly" not in csrf_cookie

    identity = client.get("/api/v1/auth/me")
    assert identity.status_code == 200
    assert identity.json()["email"] == owner_account["email"]
    assert identity.json()["role"] == "owner"
    assert identity.json()["company"] == "LifeCare Test"


def test_refresh_rotates_token_and_replay_revokes_session(client, owner_account):
    assert login(client, owner_account).status_code == 200
    old_refresh = client.cookies.get("lifecare_refresh")
    assert old_refresh

    refreshed = client.post("/api/v1/auth/refresh", headers=csrf_header(client))
    assert refreshed.status_code == 200, refreshed.text
    new_refresh = client.cookies.get("lifecare_refresh")
    assert new_refresh and new_refresh != old_refresh

    # Replaying the previous token must revoke the whole session.
    csrf_value = client.cookies.get("lifecare_csrf")
    replay_headers = {
        "X-CSRF-Token": csrf_value,
        "Cookie": f"lifecare_refresh={old_refresh}; lifecare_csrf={csrf_value}",
    }
    replay = client.post("/api/v1/auth/refresh", headers=replay_headers)
    assert replay.status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401


def test_refresh_and_logout_require_csrf(client, owner_account):
    assert login(client, owner_account).status_code == 200
    client.headers.pop("X-CSRF-Token", None)
    assert client.post("/api/v1/auth/refresh").status_code == 403
    assert client.post("/api/v1/auth/logout").status_code == 403

    logged_out = client.post("/api/v1/auth/logout", headers=csrf_header(client))
    assert logged_out.status_code == 204, f"status={logged_out.status_code}, body={logged_out.text}"
    assert client.get("/api/v1/auth/me").status_code == 401


def test_owner_can_provision_staff_with_linked_profile(client, owner_account):
    assert login(client, owner_account).status_code == 200
    response = client.post(
        "/api/v1/auth/users",
        json={
            "email": "staff@example.test",
            "display_name": "Test Staff",
            "initial_password": "Staff-Initial-Password-2026!",
            "role": "staff",
            "employee_code": "LC-TEST-01",
            "designation": "Office Assistant",
        },
    )
    assert response.status_code == 201
    assert response.json()["created"] is True
    assert response.json()["staff_profile_id"]

    with TestingSession() as db:
        db.info["company_id"] = str(owner_account["company_id"])
        profile = db.get(StaffProfile, uuid.UUID(response.json()["staff_profile_id"]))
        assert profile is not None
        assert profile.user_id is not None
        assert profile.company_id == owner_account["company_id"]


def test_password_change_rotates_current_token_and_revokes_other_sessions(client, owner_account):
    assert login(client, owner_account).status_code == 200
    with TestClient(app) as other_client:
        assert login(other_client, owner_account).status_code == 200
        old_refresh = client.cookies.get("lifecare_refresh")
        changed = client.post(
            "/api/v1/auth/change-password",
            json={
                "current_password": owner_account["password"],
                "new_password": "New-Owner-Password-2027!",
            },
            headers=csrf_header(client),
        )
        assert changed.status_code == 200, changed.text
        assert changed.json()["changed"] is True
        assert changed.json()["other_sessions_revoked"] == 1
        assert client.cookies.get("lifecare_refresh") != old_refresh
        assert client.get("/api/v1/auth/me").status_code == 200
        assert other_client.get("/api/v1/auth/me").status_code == 401

    logged_out = client.post("/api/v1/auth/logout", headers=csrf_header(client))
    assert logged_out.status_code == 204
    old_login = client.post(
        "/api/v1/auth/login",
        json={"email": owner_account["email"], "password": owner_account["password"]},
    )
    assert old_login.status_code == 401
    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": owner_account["email"], "password": "New-Owner-Password-2027!"},
    )
    assert new_login.status_code == 200



def test_login_rate_limit_blocks_repeated_failures_and_stores_only_hashes(client, owner_account):
    for attempt in range(5):
        response = client.post(
            "/api/v1/auth/login",
            json={"email": owner_account["email"], "password": "Definitely-Wrong-Password!"},
        )
        assert response.status_code == 401, f"attempt={attempt + 1}, status={response.status_code}"
    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": owner_account["email"], "password": owner_account["password"]},
    )
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0

    with TestingSession() as db:
        rows = db.query(AuthRateLimit).all()
        assert rows
        assert all(owner_account["email"] not in row.key_hash for row in rows)
        assert all(len(row.key_hash) == 64 for row in rows)
        assert any(row.bucket_type == "email_ip" and row.attempts == 5 for row in rows)


def test_one_time_owner_bootstrap_requires_secret_creates_owner_and_closes(client, monkeypatch):
    from app.routers import auth as auth_router

    monkeypatch.setattr(auth_router.settings, "initial_owner_bootstrap_token", "one-time-ci-bootstrap-token")
    payload = {
        "email": "first-owner@example.test",
        "display_name": "First LifeCare Owner",
        "password": "Strong-Owner-Password-2026!",
        "company_name": "Life Care Medical Agency",
        "company_slug": "life-care-medical-agency",
    }

    denied = client.post("/api/v1/auth/bootstrap-owner", json=payload)
    assert denied.status_code == 403

    created = client.post(
        "/api/v1/auth/bootstrap-owner",
        json=payload,
        headers={"X-LifeCare-Bootstrap-Token": "one-time-ci-bootstrap-token"},
    )
    assert created.status_code == 201, created.text
    assert created.json() == {
        "created": True,
        "email": "first-owner@example.test",
        "role": "owner",
    }

    authenticated = login(client, {
        "email": payload["email"],
        "password": payload["password"],
    })
    assert authenticated.status_code == 200
    identity = client.get("/api/v1/auth/me")
    assert identity.status_code == 200
    assert identity.json()["role"] == "owner"
    assert identity.json()["is_owner"] is True

    repeated = client.post(
        "/api/v1/auth/bootstrap-owner",
        json=payload,
        headers={"X-LifeCare-Bootstrap-Token": "one-time-ci-bootstrap-token"},
    )
    assert repeated.status_code == 409
