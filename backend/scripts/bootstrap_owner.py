"""Create the first LifeCare owner account exactly once.

Run only after reviewed migrations have been applied to a fresh development database.
Supply LIFECARE_BOOTSTRAP_* values through a secure environment, never a committed file.
"""
import os
from datetime import datetime, timezone

from sqlalchemy import func, select

from app.database import get_session_factory
from app.models import Company, Membership, User
from app.security import hash_password


def required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} must be set.")
    return value


def main() -> None:
    email = required("LIFECARE_BOOTSTRAP_EMAIL").lower()
    password = required("LIFECARE_BOOTSTRAP_PASSWORD")
    display_name = required("LIFECARE_BOOTSTRAP_DISPLAY_NAME")
    company_name = required("LIFECARE_BOOTSTRAP_COMPANY_NAME")
    company_slug = required("LIFECARE_BOOTSTRAP_COMPANY_SLUG").lower()
    if len(password) < 12:
        raise RuntimeError("Bootstrap password must contain at least 12 characters.")

    db = get_session_factory()()
    try:
        if db.scalar(select(func.count()).select_from(User)) or db.scalar(select(func.count()).select_from(Company)):
            raise RuntimeError("Bootstrap refused: a user or company already exists.")
        company = Company(name=company_name, slug=company_slug, is_active=True)
        user = User(email_normalized=email, password_hash=hash_password(password),
                    display_name=display_name, is_active=True, is_owner=True,
                    password_changed_at=datetime.now(timezone.utc))
        db.add_all([company, user])
        db.flush()
        db.add(Membership(user_id=user.id, company_id=company.id, role="owner", is_active=True))
        db.commit()
        print("Initial LifeCare owner account created. Remove bootstrap environment variables now.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
