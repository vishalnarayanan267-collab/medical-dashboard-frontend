"""Company-scoped customer master with encrypted phone storage."""
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import Principal, get_current_principal, require_roles
from ..models import AuditEvent, Customer
from ..phone_crypto import decrypt_customer_phone, encrypt_customer_phone, normalize_phone

router = APIRouter(prefix="/customers", tags=["customer master"])


class CustomerCreate(BaseModel):
    customer_code: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=24)

    @field_validator("customer_code", "name")
    @classmethod
    def trim_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be blank.")
        return value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        return normalize_phone(value) if value else None


class CustomerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=24)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Customer name cannot be blank.")
        return value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        return normalize_phone(value) if value else None


def _audit(db: Session, request: Request, principal: Principal, action: str, customer_id: UUID):
    db.add(AuditEvent(
        company_id=principal.company.id,
        actor_user_id=principal.user.id,
        action=action,
        resource_type="customer",
        resource_id=str(customer_id),
        outcome="success",
        request_id=request.headers.get("X-Request-ID") or str(uuid4()),
        metadata_json={},
    ))


def _to_dict(customer: Customer):
    phone = None
    if customer.phone_ciphertext:
        try:
            phone = decrypt_customer_phone(
                customer.phone_ciphertext,
                customer.phone_key_version or "",
                str(customer.company_id),
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail="Customer phone decryption is unavailable.") from exc
    return {
        "id": str(customer.id),
        "customer_code": customer.customer_code,
        "name": customer.name,
        "phone": phone,
        "is_active": customer.is_active,
        "created_at": customer.created_at.isoformat() if customer.created_at else None,
    }


@router.get("")
def list_customers(
    q: str | None = Query(default=None, max_length=100),
    include_inactive: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: Principal = Depends(require_roles("owner", "admin", "reviewer", "staff")),
    db: Session = Depends(get_db),
):
    query = select(Customer).where(Customer.company_id == principal.company.id)
    if not include_inactive or principal.membership.role == "staff":
        query = query.where(Customer.is_active.is_(True))
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.where((Customer.name.ilike(term)) | (Customer.customer_code.ilike(term)))
    rows = db.scalars(query.order_by(Customer.name.asc()).limit(limit).offset(offset)).all()
    return [_to_dict(customer) for customer in rows]


@router.get("/{customer_id}")
def get_customer(customer_id: UUID,
                 principal: Principal = Depends(require_roles("owner", "admin", "reviewer", "staff")),
                 db: Session = Depends(get_db)):
    customer = db.scalar(select(Customer).where(
        Customer.id == customer_id,
        Customer.company_id == principal.company.id,
    ))
    if customer is None or (not customer.is_active and principal.membership.role == "staff"):
        raise HTTPException(status_code=404, detail="Customer not found.")
    return _to_dict(customer)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_customer(payload: CustomerCreate, request: Request,
                    principal: Principal = Depends(require_roles("owner", "admin", "reviewer")),
                    db: Session = Depends(get_db)):
    ciphertext, key_version = (None, None)
    if payload.phone:
        try:
            ciphertext, key_version = encrypt_customer_phone(payload.phone, str(principal.company.id))
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail="Customer phone encryption is not configured.") from exc
    customer = Customer(
        company_id=principal.company.id,
        customer_code=payload.customer_code,
        name=payload.name,
        phone_ciphertext=ciphertext,
        phone_key_version=key_version,
        is_active=True,
    )
    db.add(customer)
    try:
        db.flush()
        _audit(db, request, principal, "customer.created", customer.id)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="A customer with this code already exists.") from exc
    db.refresh(customer)
    return _to_dict(customer)


@router.patch("/{customer_id}")
def update_customer(customer_id: UUID, payload: CustomerUpdate, request: Request,
                    principal: Principal = Depends(require_roles("owner", "admin", "reviewer")),
                    db: Session = Depends(get_db)):
    customer = db.scalar(select(Customer).where(
        Customer.id == customer_id,
        Customer.company_id == principal.company.id,
    ).with_for_update())
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found.")
    changes = payload.model_fields_set
    if "name" in changes and payload.name is not None:
        customer.name = payload.name
    if "phone" in changes:
        if payload.phone:
            try:
                customer.phone_ciphertext, customer.phone_key_version = encrypt_customer_phone(
                    payload.phone, str(principal.company.id)
                )
            except RuntimeError as exc:
                raise HTTPException(status_code=503, detail="Customer phone encryption is not configured.") from exc
        else:
            customer.phone_ciphertext = None
            customer.phone_key_version = None
    if "is_active" in changes and payload.is_active is not None:
        customer.is_active = payload.is_active
    _audit(db, request, principal, "customer.updated", customer.id)
    db.commit()
    db.refresh(customer)
    return _to_dict(customer)
