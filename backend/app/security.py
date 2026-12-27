from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from .config import get_settings

_password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    if len(password) < 12:
        raise ValueError("Password must contain at least 12 characters.")
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def new_refresh_token(session_id=None) -> str:
    """Create an opaque refresh token bound to its persisted session UUID."""
    return f"{session_id or uuid4()}.{secrets.token_urlsafe(48)}"


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_access_token(subject: str, session_id: str, company_id: str, membership_id: str) -> str:
    settings = get_settings()
    if not settings.jwt_secret_key or len(settings.jwt_secret_key.encode("utf-8")) < 32:
        raise RuntimeError("Set JWT_SECRET_KEY to a random secret of at least 32 bytes.")
    now = datetime.now(timezone.utc)
    payload = {"sub": subject, "sid": session_id, "cid": company_id, "mid": membership_id,
               "token_type": "access", "iat": now,
               "exp": now + timedelta(minutes=settings.jwt_access_token_minutes),
               "iss": "lifecare-bi-api", "aud": "lifecare-bi-client"}
    return jwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    if not settings.jwt_secret_key or len(settings.jwt_secret_key.encode("utf-8")) < 32:
        raise RuntimeError("JWT_SECRET_KEY is not configured securely.")
    payload = jwt.decode(token, settings.jwt_secret_key, algorithms=["HS256"],
                         issuer="lifecare-bi-api", audience="lifecare-bi-client",
                         options={"require": ["sub", "sid", "cid", "mid", "token_type", "exp", "iat", "iss", "aud"]})
    if payload.get("token_type") != "access":
        raise jwt.InvalidTokenError("Wrong token type.")
    return payload
