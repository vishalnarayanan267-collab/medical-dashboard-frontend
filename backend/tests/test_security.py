from types import SimpleNamespace
from uuid import uuid4
import pytest
from app import security


def test_password_hash_round_trip():
    hashed = security.hash_password("CorrectHorseBatteryStaple!2026")
    assert hashed != "CorrectHorseBatteryStaple!2026"
    assert security.verify_password("CorrectHorseBatteryStaple!2026", hashed)
    assert not security.verify_password("wrong-password", hashed)


def test_password_minimum_length_is_enforced():
    with pytest.raises(ValueError):
        security.hash_password("short")


def test_access_token_requires_strong_secret(monkeypatch):
    monkeypatch.setattr(security, "get_settings", lambda: SimpleNamespace(
        jwt_secret_key="too-short", jwt_access_token_minutes=15))
    with pytest.raises(RuntimeError):
        security.create_access_token(str(uuid4()), str(uuid4()), str(uuid4()), str(uuid4()))


def test_access_token_round_trip_is_session_bound(monkeypatch):
    monkeypatch.setattr(security, "get_settings", lambda: SimpleNamespace(
        jwt_secret_key="a" * 64, jwt_access_token_minutes=15))
    user_id, session_id, company_id, membership_id = [str(uuid4()) for _ in range(4)]
    claims = security.decode_access_token(
        security.create_access_token(user_id, session_id, company_id, membership_id))
    assert claims["sub"] == user_id
    assert claims["sid"] == session_id
    assert claims["cid"] == company_id
    assert claims["mid"] == membership_id


def test_serverless_database_pool_is_single_connection_and_disables_prepare():
    from app.database import _engine_options

    options = _engine_options()
    assert options["pool_size"] == 1
    assert options["max_overflow"] == 0
    assert options["pool_pre_ping"] is True
    assert options["pool_recycle"] == 300
    assert options["connect_args"]["prepare_threshold"] is None
