from dataclasses import dataclass
import secrets
from datetime import datetime, timezone
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from .database import get_db
from .models import Company, Membership, User, UserSession
from .security import decode_access_token


@dataclass(frozen=True)
class Principal:
    user: User
    membership: Membership
    company: Company
    session: UserSession


def get_current_principal(request: Request, db: Session = Depends(get_db)) -> Principal:
    # Cookie-authenticated unsafe requests require the double-submit CSRF token.
    if request.method.upper() in {"POST", "PUT", "PATCH", "DELETE"} and request.cookies.get("lifecare_access"):
        csrf_cookie = request.cookies.get("lifecare_csrf")
        csrf_header = request.headers.get("X-CSRF-Token")
        if not csrf_cookie or not csrf_header or not secrets.compare_digest(csrf_cookie, csrf_header):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF validation failed.")
    token = request.cookies.get("lifecare_access")
    if not token:
        authorization = request.headers.get("Authorization", "")
        if authorization.startswith("Bearer "):
            token = authorization[7:].strip()
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    try:
        claims = decode_access_token(token)
        user_id, session_id = UUID(claims["sub"]), UUID(claims["sid"])
        company_id, membership_id = UUID(claims["cid"]), UUID(claims["mid"])
    except (jwt.InvalidTokenError, KeyError, ValueError, TypeError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session.")

    # Bind every transaction in this request session to the company from the signed token.
    db.info["company_id"] = str(company_id)
    session = db.get(UserSession, session_id)
    if (session is None or session.revoked_at is not None or
        session.expires_at <= datetime.now(timezone.utc) or
        session.user_id != user_id or session.company_id != company_id or
        session.membership_id != membership_id):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session is no longer active.")

    user, membership, company = db.get(User, user_id), db.get(Membership, membership_id), db.get(Company, company_id)
    if (user is None or not user.is_active or membership is None or not membership.is_active or
        membership.user_id != user_id or membership.company_id != company_id or
        company is None or not company.is_active):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account access is inactive.")
    return Principal(user=user, membership=membership, company=company, session=session)


def require_roles(*roles: str):
    def dependency(principal: Principal = Depends(get_current_principal)) -> Principal:
        if principal.membership.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have permission to perform this action.")
        return principal
    return dependency
