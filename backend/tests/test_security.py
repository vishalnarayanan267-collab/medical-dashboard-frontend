from types import SimpleNamespace

import pytest

from app import security


def test_password_hash_round_trip():
    password_hash = security.hash_password("CorrectHorseBatteryStaple!2026")
    assert password_hash != "CorrectHorseBatteryStaple!2026"
    assert security.verify_password("CorrectHorseBatteryStaple!2026", password_hash)
    assert not security.verify_password("wrong-password", password_hash)


def test_password_minimum_length_is_enforced():
    with pytest.raises(ValueError):
        security.hash_password("short")


def test_access_token_requires_strong_secret(monkeypatch):
    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: SimpleNamespace(jwt_secret_key="too-short", jwt_access_token_minutes=30),
    )
    with pytest.raises(RuntimeError):
        security.create_access_token("user-1", "owner")


def test_access_token_round_trip(monkeypatch):
    secret = "a" * 64
    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: SimpleNamespace(jwt_secret_key=secret, jwt_access_token_minutes=30),
    )
    token = security.create_access_token("user-1", "owner")
    payload = security.decode_access_token(token)
    assert payload["sub"] == "user-1"
    assert payload["role"] == "owner"
