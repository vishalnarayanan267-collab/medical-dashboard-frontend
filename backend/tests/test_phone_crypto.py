from types import SimpleNamespace

import pytest

from app import phone_crypto


TEST_KEY = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="


def test_phone_encryption_is_company_bound_and_round_trips(monkeypatch):
    monkeypatch.setattr(phone_crypto, "get_settings", lambda: SimpleNamespace(
        customer_phone_keys_json='{"test-v1":"' + TEST_KEY + '"}',
        customer_phone_active_key_version="test-v1",
    ))
    encrypted, version = phone_crypto.encrypt_customer_phone("+91 98765-43210", "company-a")
    assert version == "test-v1"
    assert b"9876543210" not in encrypted
    assert phone_crypto.decrypt_customer_phone(encrypted, version, "company-a") == "+919876543210"
    with pytest.raises(RuntimeError):
        phone_crypto.decrypt_customer_phone(encrypted, version, "company-b")


def test_phone_encryption_detects_ciphertext_tampering(monkeypatch):
    monkeypatch.setattr(phone_crypto, "get_settings", lambda: SimpleNamespace(
        customer_phone_keys_json='{"test-v1":"' + TEST_KEY + '"}',
        customer_phone_active_key_version="test-v1",
    ))
    encrypted, version = phone_crypto.encrypt_customer_phone("9876543210", "company-a")
    tampered = encrypted[:-1] + bytes([encrypted[-1] ^ 1])
    with pytest.raises(RuntimeError):
        phone_crypto.decrypt_customer_phone(tampered, version, "company-a")


def test_phone_normalization_rejects_invalid_values():
    assert phone_crypto.normalize_phone(" +91 (98765) 43210 ") == "+919876543210"
    with pytest.raises(ValueError):
        phone_crypto.normalize_phone("call me")


def test_production_settings_require_valid_phone_keyring():
    from app.config import Settings

    with pytest.raises(ValueError):
        Settings(
            app_env="production",
            database_url="postgresql+psycopg://app:secret@localhost/lifecare",
            jwt_secret_key="x" * 64,
            cors_allowed_origins=["https://lifecare.example"],
            customer_phone_keys_json=None,
            customer_phone_active_key_version=None,
        )

    settings = Settings(
        app_env="production",
        database_url="postgresql+psycopg://app:secret@localhost/lifecare",
        jwt_secret_key="x" * 64,
        cors_allowed_origins=["https://lifecare.example"],
        customer_phone_keys_json='{"v1":"' + TEST_KEY + '"}',
        customer_phone_active_key_version="v1",
    )
    assert settings.customer_phone_active_key_version == "v1"
