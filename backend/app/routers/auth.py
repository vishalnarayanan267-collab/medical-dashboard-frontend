from datetime import datetime, timedelta, timezone
import secrets
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..dependencies import Principal, get_current_principal, require_roles
from ..models import AuditEvent, Company, Membership, StaffProfile, User, UserSession
from ..rate_limit import check_login_limits, clear_email_ip_bucket, record_login_failure
from ..security import create_access_token, hash_password, hash_refresh_token, new_refresh_token, verify_password

router = APIRouter(prefix="/auth", tags=["authentication"])
settings = get_settings()
ACCESS_COOKIE, REFRESH_COOKIE, CSRF_COOKIE = "lifecare_access", "lifecare_refresh", "lifecare_csrf"


class LoginInput(BaseModel):
    email: str = Field(min_length=4, max_length=254)
    password: str = Field(min_length=1, max_length=1024)
    company_slug: str | None = Field(default=None, min_length=2, max_length=80)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()



class BootstrapOwnerInput(BaseModel):
    email: str = Field(min_length=4, max_length=254)
    display_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=12, max_length=1024)
    company_name: str = Field(default="Life Care Medical Agency", min_length=2, max_length=160)
    company_slug: str = Field(default="life-care-medical-agency", min_length=3, max_length=80)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or "." not in value.rsplit("@", 1)[-1]:
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("company_slug")
    @classmethod
    def validate_slug(cls, value: str) -> str:
        import re
        value = value.strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,79}", value):
            raise ValueError("Company slug must use 3–80 lowercase letters, numbers or hyphens.")
        return value


class PasswordChangeInput(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=12, max_length=1024)

    @field_validator("new_password")
    @classmethod
    def new_password_must_differ(cls, value: str) -> str:
        if len(value) < 12:
            raise ValueError("New password must contain at least 12 characters.")
        return value


class UserStatusInput(BaseModel):
    is_active: bool


class ProvisionUserInput(BaseModel):
    email: str = Field(min_length=4, max_length=254)
    display_name: str = Field(min_length=2, max_length=160)
    initial_password: str = Field(min_length=12, max_length=1024)
    role: str = Field(pattern="^(staff|reviewer|admin)$")
    employee_code: str | None = Field(default=None, max_length=40)
    designation: str | None = Field(default=None, max_length=120)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


def _secure_cookie() -> bool:
    return settings.app_env.lower() == "production"


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    csrf = secrets.token_urlsafe(32)
    response.set_cookie(ACCESS_COOKIE, access_token, httponly=True, secure=_secure_cookie(),
                        samesite="lax", path=settings.api_prefix, max_age=settings.jwt_access_token_minutes * 60)
    response.set_cookie(REFRESH_COOKIE, refresh_token, httponly=True, secure=_secure_cookie(),
                        samesite="lax", path=f"{settings.api_prefix}/auth", max_age=settings.refresh_token_days * 86400)
    response.set_cookie(CSRF_COOKIE, csrf, httponly=False, secure=_secure_cookie(),
                        samesite="lax", path="/", max_age=settings.refresh_token_days * 86400)


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path=settings.api_prefix, secure=_secure_cookie(), httponly=True, samesite="lax")
    response.delete_cookie(REFRESH_COOKIE, path=f"{settings.api_prefix}/auth", secure=_secure_cookie(), httponly=True, samesite="lax")
    response.delete_cookie(CSRF_COOKIE, path="/", secure=_secure_cookie(), httponly=False, samesite="lax")


def _require_csrf(request: Request) -> None:
    cookie, header = request.cookies.get(CSRF_COOKIE), request.headers.get("X-CSRF-Token")
    if not cookie or not header or not secrets.compare_digest(cookie, header):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF validation failed.")


def _issue_access(session: UserSession) -> str:
    return create_access_token(str(session.user_id), str(session.id), str(session.company_id), str(session.membership_id))



@router.post("/bootstrap-owner", status_code=status.HTTP_201_CREATED)
def bootstrap_owner(payload: BootstrapOwnerInput, request: Request,
                    x_lifecare_bootstrap_token: str | None = Header(default=None, alias="X-LifeCare-Bootstrap-Token"),
                    db: Session = Depends(get_db)):
    """One-time first-owner setup protected by a Vercel-only bootstrap secret."""
    buckets = check_login_limits(db, payload.email, request)
    expected = settings.initial_owner_bootstrap_token
    if not expected or not x_lifecare_bootstrap_token or not secrets.compare_digest(
        expected, x_lifecare_bootstrap_token
    ):
        record_login_failure(db, buckets)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Owner setup is unavailable or the setup code is invalid.")

    # Serialize concurrent bootstrap calls so only one initial company/user can win.
    db.execute(text("SELECT pg_advisory_xact_lock(73120261229)"))
    if db.scalar(select(User.id).limit(1)) is not None or db.scalar(select(Company.id).limit(1)) is not None:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Initial owner setup has already been completed.")
    if db.scalar(select(User.id).where(User.email_normalized == payload.email)) is not None:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    company = Company(name=payload.company_name.strip(), slug=payload.company_slug, is_active=True)
    user = User(
        email_normalized=payload.email,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name.strip(),
        is_active=True,
        is_owner=True,
        password_changed_at=datetime.now(timezone.utc),
    )
    db.add_all([company, user])
    db.flush()
    membership = Membership(user_id=user.id, company_id=company.id, role="owner", is_active=True)
    db.add(membership)
    clear_email_ip_bucket(db, buckets)
    db.commit()
    return {"created": True, "email": user.email_normalized, "role": "owner"}


@router.post("/login")
def login(payload: LoginInput, request: Request, response: Response, db: Session = Depends(get_db)):
    buckets = check_login_limits(db, payload.email, request)
    user = db.scalar(select(User).where(User.email_normalized == payload.email).with_for_update())
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        record_login_failure(db, buckets)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    query = (select(Membership, Company).join(Company, Company.id == Membership.company_id)
             .where(Membership.user_id == user.id, Membership.is_active.is_(True), Company.is_active.is_(True)))
    if payload.company_slug:
        query = query.where(Company.slug == payload.company_slug)
    memberships = db.execute(query).all()
    if len(memberships) != 1:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No unique active company membership is available.")
    membership, company = memberships[0]
    clear_email_ip_bucket(db, buckets)
    session_id = uuid4()
    refresh_token = new_refresh_token(session_id)
    now = datetime.now(timezone.utc)
    session = UserSession(id=session_id, user_id=user.id, company_id=company.id, membership_id=membership.id,
                          refresh_token_hash=hash_refresh_token(refresh_token),
                          expires_at=now + timedelta(days=settings.refresh_token_days), last_used_at=now)
    db.add(session)
    db.commit()
    db.refresh(session)
    _set_auth_cookies(response, _issue_access(session), refresh_token)
    return {"authenticated": True, "csrf_header": "X-CSRF-Token"}


@router.post("/refresh")
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    _require_csrf(request)
    token = request.cookies.get(REFRESH_COOKIE)
    if not token or "." not in token:
        _clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session is missing.")
    try:
        session_id = UUID(token.split(".", 1)[0])
    except ValueError:
        _clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session is invalid.")
    session = db.scalar(select(UserSession).where(UserSession.id == session_id).with_for_update())
    if session is None or session.revoked_at is not None:
        _clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session is no longer active.")
    if not secrets.compare_digest(session.refresh_token_hash, hash_refresh_token(token)):
        session.revoked_at = datetime.now(timezone.utc)
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token reuse detected; sign in again.")
    now = datetime.now(timezone.utc)
    if session.expires_at <= now:
        session.revoked_at = now
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session has expired.")
    user, membership, company = db.get(User, session.user_id), db.get(Membership, session.membership_id), db.get(Company, session.company_id)
    if user is None or not user.is_active or membership is None or not membership.is_active or company is None or not company.is_active:
        session.revoked_at = now
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account access is inactive.")
    rotated = new_refresh_token(session.id)
    session.refresh_token_hash, session.last_used_at = hash_refresh_token(rotated), now
    db.commit()
    _set_auth_cookies(response, _issue_access(session), rotated)
    return {"authenticated": True, "csrf_header": "X-CSRF-Token"}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    _require_csrf(request)
    token = request.cookies.get(REFRESH_COOKIE)
    if token and "." in token:
        try:
            session = db.get(UserSession, UUID(token.split(".", 1)[0]))
            if session is not None and session.revoked_at is None:
                session.revoked_at = datetime.now(timezone.utc)
                db.commit()
        except ValueError:
            pass
    _clear_auth_cookies(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me")
def me(principal: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    profile = db.scalar(select(StaffProfile).where(StaffProfile.user_id == principal.user.id,
                                                   StaffProfile.company_id == principal.company.id))
    return {"id": str(principal.user.id), "email": principal.user.email_normalized,
            "display_name": principal.user.display_name, "role": principal.membership.role,
            "company": principal.company.name, "staff_profile_id": str(profile.id) if profile else None}




@router.post("/change-password")
def change_password(payload: PasswordChangeInput, request: Request, response: Response,
                    db: Session = Depends(get_db),
                    principal: Principal = Depends(get_current_principal)):
    _require_csrf(request)
    if not verify_password(payload.current_password, principal.user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect.")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Choose a new password different from your current password.")

    now = datetime.now(timezone.utc)
    principal.user.password_hash = hash_password(payload.new_password)
    principal.user.password_changed_at = now

    other_sessions = db.scalars(select(UserSession).where(
        UserSession.user_id == principal.user.id,
        UserSession.id != principal.session.id,
        UserSession.revoked_at.is_(None),
    )).all()
    for session in other_sessions:
        session.revoked_at = now

    rotated = new_refresh_token(principal.session.id)
    principal.session.refresh_token_hash = hash_refresh_token(rotated)
    principal.session.last_used_at = now
    db.add(AuditEvent(
        company_id=principal.company.id,
        actor_user_id=principal.user.id,
        action="auth.password_changed",
        resource_type="user",
        resource_id=str(principal.user.id),
        outcome="success",
        request_id=request.headers.get("X-Request-ID") or str(uuid4()),
        metadata_json={"other_sessions_revoked": len(other_sessions)},
    ))
    db.commit()
    _set_auth_cookies(response, _issue_access(principal.session), rotated)
    return {"changed": True, "other_sessions_revoked": len(other_sessions)}

@router.post("/users", status_code=status.HTTP_201_CREATED)
def provision_user(payload: ProvisionUserInput, request: Request, db: Session = Depends(get_db),
                   principal: Principal = Depends(require_roles("owner", "admin"))):
    _require_csrf(request)
    if principal.membership.role == "admin" and payload.role != "staff":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrators may provision staff accounts only.")
    if db.scalar(select(User.id).where(User.email_normalized == payload.email)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")
    if payload.role == "staff" and (not payload.employee_code or not payload.designation):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Staff accounts require employee_code and designation.")
    user = User(email_normalized=payload.email, password_hash=hash_password(payload.initial_password),
                display_name=payload.display_name.strip(), is_active=True, is_owner=False,
                password_changed_at=datetime.now(timezone.utc))
    db.add(user)
    db.flush()
    membership = Membership(user_id=user.id, company_id=principal.company.id, role=payload.role, is_active=True)
    db.add(membership)
    profile_id = None
    if payload.role == "staff":
        profile = StaffProfile(company_id=principal.company.id, user_id=user.id,
                               employee_code=payload.employee_code.strip(), full_name=payload.display_name.strip(),
                               designation=payload.designation.strip(), is_active=True)
        db.add(profile)
        db.flush()
        profile_id = str(profile.id)
    db.commit()
    return {"created": True, "user_id": str(user.id), "role": payload.role, "staff_profile_id": profile_id}


@router.patch("/users/{user_id}/status")
def update_user_status(user_id: UUID, payload: UserStatusInput, request: Request,
                       db: Session = Depends(get_db),
                       principal: Principal = Depends(require_roles("owner", "admin"))):
    _require_csrf(request)
    if user_id == principal.user.id:
        raise HTTPException(status_code=409, detail="You cannot deactivate or reactivate your own account.")
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None or user.is_owner:
        raise HTTPException(status_code=404, detail="Managed user account not found.")
    membership = db.scalar(select(Membership).where(
        Membership.user_id == user_id,
        Membership.company_id == principal.company.id,
    ).with_for_update())
    if membership is None:
        raise HTTPException(status_code=404, detail="User is not a member of this company.")
    if principal.membership.role == "admin" and membership.role != "staff":
        raise HTTPException(status_code=403, detail="Administrators may manage staff accounts only.")

    now = datetime.now(timezone.utc)
    user.is_active = payload.is_active
    membership.is_active = payload.is_active
    profile = db.scalar(select(StaffProfile).where(
        StaffProfile.company_id == principal.company.id,
        StaffProfile.user_id == user_id,
    ).with_for_update())
    if profile is not None:
        profile.is_active = payload.is_active

    revoked_count = 0
    if not payload.is_active:
        sessions = db.scalars(select(UserSession).where(
            UserSession.user_id == user_id,
            UserSession.company_id == principal.company.id,
            UserSession.revoked_at.is_(None),
        ).with_for_update()).all()
        for session in sessions:
            session.revoked_at = now
        revoked_count = len(sessions)

    action = "user.reactivated" if payload.is_active else "user.deactivated"
    db.add(AuditEvent(
        company_id=principal.company.id,
        actor_user_id=principal.user.id,
        action=action,
        resource_type="user",
        resource_id=str(user_id),
        outcome="success",
        request_id=request.headers.get("X-Request-ID") or str(uuid4()),
        metadata_json={"role": membership.role, "revoked_sessions": revoked_count},
    ))
    db.commit()
    return {"updated": True, "user_id": str(user_id), "is_active": payload.is_active,
            "revoked_sessions": revoked_count}
