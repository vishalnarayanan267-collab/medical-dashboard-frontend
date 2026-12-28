"""Create the first LifeCare owner account exactly once.

Interactive mode prompts for the owner email and hides the password. Environment
variables remain supported for controlled automation, but never pass passwords
on the command line or commit them to files.
"""
import getpass
import os
import re
import sys
from datetime import datetime, timezone

from sqlalchemy import func, select

from app.database import get_session_factory
from app.models import Company, Membership, User
from app.security import hash_password


def setting(name: str, prompt: str, default: str | None = None) -> str:
    value = os.environ.get(name, "").strip()
    if value:
        return value
    if not sys.stdin.isatty():
        raise RuntimeError(f"{name} must be supplied in the environment when running non-interactively.")
    suffix = f" [{default}]" if default else ""
    answer = input(f"{prompt}{suffix}: ").strip()
    return answer or (default or "")


def bootstrap_password() -> str:
    value = os.environ.get("LIFECARE_BOOTSTRAP_PASSWORD")
    if value:
        password = value
    else:
        if not sys.stdin.isatty():
            raise RuntimeError("LIFECARE_BOOTSTRAP_PASSWORD is required in non-interactive mode.")
        password = getpass.getpass("Create the initial LifeCare Owner password: ")
        confirmation = getpass.getpass("Confirm the password: ")
        if password != confirmation:
            raise RuntimeError("Passwords do not match.")
    if len(password) < 12:
        raise RuntimeError("Bootstrap password must contain at least 12 characters.")
    return password


def main() -> None:
    email = setting("LIFECARE_BOOTSTRAP_EMAIL", "Owner email address").lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise RuntimeError("Enter a valid owner email address.")
    password = bootstrap_password()
    display_name = setting("LIFECARE_BOOTSTRAP_DISPLAY_NAME", "Owner display name")
    company_name = setting("LIFECARE_BOOTSTRAP_COMPANY_NAME", "Company name", "Life Care Medical Agency")
    company_slug = setting("LIFECARE_BOOTSTRAP_COMPANY_SLUG", "Company slug", "life-care-medical-agency").lower()
    if not display_name:
        raise RuntimeError("Owner display name cannot be blank.")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,79}", company_slug):
        raise RuntimeError("Company slug must use 3–80 lowercase letters, numbers or hyphens.")

    db = get_session_factory()()
    try:
        if db.scalar(select(func.count()).select_from(User)) or db.scalar(select(func.count()).select_from(Company)):
            raise RuntimeError("Bootstrap refused: a user or company already exists.")
        company = Company(name=company_name, slug=company_slug, is_active=True)
        user = User(
            email_normalized=email,
            password_hash=hash_password(password),
            display_name=display_name,
            is_active=True,
            is_owner=True,
            password_changed_at=datetime.now(timezone.utc),
        )
        db.add_all([company, user])
        db.flush()
        db.add(Membership(user_id=user.id, company_id=company.id, role="owner", is_active=True))
        db.commit()
        print(f"Initial LifeCare Owner account created for {email}.")
        print("Remove any LIFECARE_BOOTSTRAP_* environment variables now.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
