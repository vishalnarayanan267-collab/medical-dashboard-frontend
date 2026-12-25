from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_endpoint_is_available():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readiness_fails_closed_without_database(monkeypatch):
    from app import main

    def unavailable():
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(main, "check_database", unavailable)
    response = client.get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json()["detail"] == "Database is not ready."


def test_api_responses_include_security_headers():
    response = client.get("/api/v1/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-request-id"]


def test_request_id_is_server_generated_not_reflected():
    response = client.get("/api/v1/health", headers={"X-Request-ID": "attacker-controlled"})
    assert response.headers["x-request-id"] != "attacker-controlled"
