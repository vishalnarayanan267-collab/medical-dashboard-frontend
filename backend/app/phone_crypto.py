"""AES-256-GCM encryption for customer phone numbers.

Ciphertext layout is 12-byte nonce followed by authenticated ciphertext+tag.
AAD binds the ciphertext to the LifeCare company and key version.
"""
import base64
import json
import re
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .config import get_settings


def _keyring():
    settings = get_settings()
    if not settings.customer_phone_keys_json or not settings.customer_phone_active_key_version:
        raise RuntimeError("Customer phone encryption is not configured.")
    try:
        encoded = json.loads(settings.customer_phone_keys_json)
        if not isinstance(encoded, dict) or not encoded:
            raise ValueError("Keyring must be a non-empty JSON object.")
        keys = {version: base64.b64decode(value, validate=True) for version, value in encoded.items() if isinstance(version, str) and isinstance(value, str)}
    except (ValueError, TypeError, AttributeError, json.JSONDecodeError) as exc:
        raise RuntimeError("Customer phone encryption keyring is invalid.") from exc
    if any(len(key) != 32 for key in keys.values()):
        raise RuntimeError("Every customer phone key must be 32 bytes.")
    active = settings.customer_phone_active_key_version
    if active not in keys:
        raise RuntimeError("Active customer phone encryption key version is unavailable.")
    return keys, active


def normalize_phone(phone: str) -> str:
    value = re.sub(r"[\s()\-]", "", phone.strip())
    if not re.fullmatch(r"\+?[0-9]{7,15}", value):
        raise ValueError("Enter a valid phone number with 7 to 15 digits.")
    return value


def encrypt_customer_phone(phone: str, company_id: str) -> tuple[bytes, str]:
    normalized = normalize_phone(phone)
    keys, version = _keyring()
    nonce = secrets.token_bytes(12)
    aad = f"lifecare:customer-phone:v1:{company_id}:{version}".encode("utf-8")
    ciphertext = AESGCM(keys[version]).encrypt(nonce, normalized.encode("utf-8"), aad)
    return nonce + ciphertext, version


def decrypt_customer_phone(ciphertext: bytes, key_version: str, company_id: str) -> str:
    keys, _ = _keyring()
    key = keys.get(key_version)
    if key is None:
        raise RuntimeError("Customer phone encryption key version is unavailable.")
    if len(ciphertext) < 29:
        raise RuntimeError("Customer phone ciphertext is malformed.")
    nonce, encrypted = ciphertext[:12], ciphertext[12:]
    aad = f"lifecare:customer-phone:v1:{company_id}:{key_version}".encode("utf-8")
    try:
        return AESGCM(key).decrypt(nonce, encrypted, aad).decode("utf-8")
    except (InvalidTag, UnicodeDecodeError) as exc:
        raise RuntimeError("Customer phone ciphertext authentication failed.") from exc
