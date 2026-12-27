"""Database-backed login throttling with privacy-preserving bucket identifiers."""
from datetime import datetime, timedelta, timezone
import hashlib
import hmac

from fastapi import HTTPException, Request, status
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from .config import get_settings
from .models import AuthRateLimit

WINDOW = timedelta(minutes=15)
EMAIL_IP_LIMIT = 5
IP_LIMIT = 60


def _fingerprint(scope: str, value: str) -> str:
    secret = get_settings().jwt_secret_key
    if not secret:
        raise RuntimeError("JWT_SECRET_KEY is required for login rate limiting.")
    return hmac.new(secret.encode("utf-8"), f"{scope}:{value}".encode("utf-8"), hashlib.sha256).hexdigest()


def _bucket_specs(email: str, request: Request):
    ip = request.client.host if request.client else "unknown"
    return (
        (_fingerprint("email-ip", f"{email.lower()}|{ip}"), "email_ip", EMAIL_IP_LIMIT),
        (_fingerprint("ip", ip), "ip", IP_LIMIT),
    )


def _lock_buckets(db: Session, specs, now: datetime):
    rows = []
    for key_hash, bucket_type, limit in specs:
        db.execute(pg_insert(AuthRateLimit).values(
            key_hash=key_hash,
            bucket_type=bucket_type,
            window_started_at=now,
            attempts=0,
            updated_at=now,
        ).on_conflict_do_nothing(index_elements=["key_hash"]))
        row = db.scalar(select(AuthRateLimit).where(AuthRateLimit.key_hash == key_hash).with_for_update())
        if row.window_started_at + WINDOW <= now:
            row.window_started_at = now
            row.attempts = 0
            row.blocked_until = None
        row.updated_at = now
        rows.append((row, limit))
    return rows


def check_login_limits(db: Session, email: str, request: Request, now: datetime | None = None):
    now = now or datetime.now(timezone.utc)
    # Opportunistic retention cleanup: no email or IP is stored in clear text.
    db.execute(delete(AuthRateLimit).where(AuthRateLimit.updated_at < now - timedelta(days=1)))
    buckets = _lock_buckets(db, _bucket_specs(email, request), now)
    for row, limit in buckets:
        if row.blocked_until and row.blocked_until > now:
            retry_after = max(1, int((row.blocked_until - now).total_seconds()))
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many login attempts. Try again later.",
                headers={"Retry-After": str(retry_after)},
            )
        if row.attempts >= limit:
            row.blocked_until = now + WINDOW
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many login attempts. Try again later.",
                headers={"Retry-After": str(int(WINDOW.total_seconds()))},
            )
    return buckets


def record_login_failure(db: Session, buckets, now: datetime | None = None) -> None:
    now = now or datetime.now(timezone.utc)
    for row, limit in buckets:
        row.attempts += 1
        row.updated_at = now
        if row.attempts >= limit:
            row.blocked_until = now + WINDOW
    db.commit()


def clear_email_ip_bucket(db: Session, buckets) -> None:
    email_bucket = next((row for row, _ in buckets if row.bucket_type == "email_ip"), None)
    if email_bucket is not None:
        db.delete(email_bucket)
