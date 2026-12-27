from uuid import uuid4
import pytest
from app import security


def test_refresh_tokens_are_random_and_hashed():
    first, second = security.new_refresh_token(), security.new_refresh_token()
    assert first != second
    assert security.hash_refresh_token(first) != first
    assert security.hash_refresh_token(first) != security.hash_refresh_token(second)


def test_access_token_is_bound_to_session_and_company(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(security, "get_settings", lambda: SimpleNamespace(
        jwt_secret_key="z" * 64, jwt_access_token_minutes=15))
    user_id, session_id, company_id, membership_id = [str(uuid4()) for _ in range(4)]
    claims = security.decode_access_token(security.create_access_token(
        user_id, session_id, company_id, membership_id))
    assert claims["sub"] == user_id
    assert claims["sid"] == session_id
    assert claims["cid"] == company_id
    assert claims["mid"] == membership_id
    assert claims["token_type"] == "access"


def test_password_hash_round_trip():
    hashed = security.hash_password("CorrectHorseBatteryStaple!2026")
    assert security.verify_password("CorrectHorseBatteryStaple!2026", hashed)
    assert not security.verify_password("wrong-password", hashed)


def test_short_password_is_rejected():
    with pytest.raises(ValueError):
        security.hash_password("too-short")

def test_malformed_password_hash_fails_closed():
    assert not security.verify_password("any-password", "not-a-valid-argon2-hash")


def test_refresh_token_prefix_is_the_persisted_session_id():
    session_id = uuid4()
    token = security.new_refresh_token(session_id)
    assert token.split(".", 1)[0] == str(session_id)
    assert security.hash_refresh_token(token) != token
