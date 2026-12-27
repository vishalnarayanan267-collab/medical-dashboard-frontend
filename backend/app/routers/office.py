from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import Principal, get_current_principal, require_roles
from ..models import AuditEvent, Expense, StaffProfile, Task, User

router = APIRouter(prefix="/office", tags=["office operations"])


class TaskCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    assigned_staff_profile_id: UUID | None = None
    due_date: date | None = None

    @field_validator("title")
    @classmethod
    def title_must_contain_text(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("Task title must contain at least three non-space characters.")
        return value


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    assigned_staff_profile_id: UUID | None = None
    due_date: date | None = None
    status: str | None = Field(default=None, pattern="^(open|in_progress|done|cancelled)$")

    @field_validator("title")
    @classmethod
    def updated_title_must_contain_text(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if len(value) < 3:
            raise ValueError("Task title must contain at least three non-space characters.")
        return value





class ExpenseCreate(BaseModel):
    category: str = Field(min_length=2, max_length=60, pattern="^(travel|fuel|food|office_supplies|communication|other)$")
    description: str = Field(min_length=3, max_length=1000)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    expense_date: date
    staff_profile_id: UUID | None = None


class ExpenseDecision(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    note: str | None = Field(default=None, max_length=500)


def _expense_dict(expense: Expense, staff: StaffProfile | None = None):
    return {
        "id": str(expense.id),
        "category": expense.category,
        "description": expense.description,
        "amount": format(expense.amount, ".2f"),
        "currency": "INR",
        "expense_date": expense.expense_date.isoformat(),
        "status": expense.status,
        "staff_profile_id": str(expense.staff_profile_id) if expense.staff_profile_id else None,
        "staff_name": staff.full_name if staff else None,
        "submitted_by_user_id": str(expense.submitted_by_user_id),
        "approved_by_user_id": str(expense.approved_by_user_id) if expense.approved_by_user_id else None,
        "approved_at": expense.approved_at.isoformat() if expense.approved_at else None,
        "decision_note": expense.decision_note,
        "created_at": expense.created_at.isoformat() if expense.created_at else None,
    }

def _write_audit(db: Session, request: Request, principal: Principal, action: str, resource: str, resource_id: str):
    db.add(AuditEvent(
        company_id=principal.company.id,
        actor_user_id=principal.user.id,
        action=action,
        resource_type=resource,
        resource_id=resource_id,
        outcome="success",
        request_id=request.headers.get("X-Request-ID") or str(uuid4()),
        metadata_json={},
    ))


def _task_dict(task: Task, staff: StaffProfile | None = None):
    return {
        "id": str(task.id),
        "title": task.title,
        "description": task.description,
        "assigned_staff_profile_id": str(task.assigned_staff_profile_id) if task.assigned_staff_profile_id else None,
        "assigned_staff_name": staff.full_name if staff else None,
        "due_date": task.due_date.isoformat() if task.due_date else None,
        "status": task.status,
        "created_at": task.created_at.isoformat() if task.created_at else None,
    }


@router.get("/staff")
def list_staff(include_inactive: bool = False, principal: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    query = select(StaffProfile).where(
        StaffProfile.company_id == principal.company.id,
    ).order_by(StaffProfile.full_name)
    if principal.membership.role not in ("owner", "admin"):
        include_inactive = False
    if not include_inactive:
        query = query.where(StaffProfile.is_active.is_(True))
    if principal.membership.role == "staff":
        query = query.where(StaffProfile.user_id == principal.user.id)
    profiles = db.scalars(query).all()
    return [{
        "id": str(p.id),
        "user_id": str(p.user_id),
        "employee_code": p.employee_code,
        "full_name": p.full_name,
        "designation": p.designation,
        "responsibilities": p.responsibilities,
        "is_active": p.is_active,
    } for p in profiles]


@router.get("/tasks")
def list_tasks(principal: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    query = (
        select(Task, StaffProfile)
        .outerjoin(StaffProfile, (StaffProfile.id == Task.assigned_staff_profile_id) &
                   (StaffProfile.company_id == Task.company_id))
        .where(Task.company_id == principal.company.id)
        .order_by(Task.due_date.asc().nullslast(), Task.created_at.desc())
    )
    if principal.membership.role == "staff":
        own_profile_id = db.scalar(select(StaffProfile.id).where(
            StaffProfile.company_id == principal.company.id,
            StaffProfile.user_id == principal.user.id,
        ))
        if own_profile_id is None:
            return []
        query = query.where(Task.assigned_staff_profile_id == own_profile_id)
    rows = db.execute(query).all()
    return [_task_dict(task, staff) for task, staff in rows]


@router.post("/tasks", status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate, request: Request, db: Session = Depends(get_db),
                principal: Principal = Depends(require_roles("owner", "admin", "reviewer"))):
    if payload.assigned_staff_profile_id is not None:
        staff = db.scalar(select(StaffProfile).where(
            StaffProfile.id == payload.assigned_staff_profile_id,
            StaffProfile.company_id == principal.company.id,
            StaffProfile.is_active.is_(True),
        ))
        if staff is None:
            raise HTTPException(status_code=422, detail="Assigned staff member is not active in this company.")
    task = Task(
        company_id=principal.company.id,
        title=payload.title.strip(),
        description=payload.description.strip() if payload.description else None,
        assigned_staff_profile_id=payload.assigned_staff_profile_id,
        created_by_user_id=principal.user.id,
        due_date=payload.due_date,
        status="open",
    )
    db.add(task)
    db.flush()
    _write_audit(db, request, principal, "task.created", "task", str(task.id))
    db.commit()
    db.refresh(task)
    staff = db.scalar(select(StaffProfile).where(
        StaffProfile.id == task.assigned_staff_profile_id,
        StaffProfile.company_id == principal.company.id,
    )) if task.assigned_staff_profile_id else None
    return _task_dict(task, staff)


@router.patch("/tasks/{task_id}")
def update_task(task_id: UUID, payload: TaskUpdate, request: Request,
                db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    task = db.scalar(select(Task).where(
        Task.id == task_id,
        Task.company_id == principal.company.id,
    ).with_for_update())
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")

    changes = payload.model_dump(exclude_unset=True)
    if principal.membership.role == "staff":
        own_profile_id = db.scalar(select(StaffProfile.id).where(
            StaffProfile.company_id == principal.company.id,
            StaffProfile.user_id == principal.user.id,
        ))
        if own_profile_id is None or task.assigned_staff_profile_id != own_profile_id:
            raise HTTPException(status_code=403, detail="You can update only tasks assigned to you.")
        if set(changes) - {"status"}:
            raise HTTPException(status_code=403, detail="Staff can update task status only.")
    elif principal.membership.role not in {"owner", "admin", "reviewer"}:
        raise HTTPException(status_code=403, detail="You do not have permission to update tasks.")

    if "assigned_staff_profile_id" in changes and changes["assigned_staff_profile_id"] is not None:
        staff = db.scalar(select(StaffProfile.id).where(
            StaffProfile.id == changes["assigned_staff_profile_id"],
            StaffProfile.company_id == principal.company.id,
            StaffProfile.is_active.is_(True),
        ))
        if staff is None:
            raise HTTPException(status_code=422, detail="Assigned staff member is not active in this company.")

    for field, value in changes.items():
        setattr(task, field, value.strip() if field in {"title", "description"} and value else value)
    _write_audit(db, request, principal, "task.updated", "task", str(task.id))
    db.commit()
    db.refresh(task)
    staff = db.scalar(select(StaffProfile).where(
        StaffProfile.id == task.assigned_staff_profile_id,
        StaffProfile.company_id == principal.company.id,
    )) if task.assigned_staff_profile_id else None
    return _task_dict(task, staff)


@router.get("/summary")
def office_summary(principal: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    staff_query = select(StaffProfile).where(
        StaffProfile.company_id == principal.company.id,
        StaffProfile.is_active.is_(True),
    )
    task_status_query = select(Task.status, func.count(Task.id)).where(
        Task.company_id == principal.company.id
    )
    overdue_query = select(func.count(Task.id)).where(
        Task.company_id == principal.company.id,
        Task.due_date < datetime.now(ZoneInfo("Asia/Kolkata")).date(),
        Task.status.in_(("open", "in_progress")),
    )
    if principal.membership.role == "staff":
        own_profile_id = db.scalar(select(StaffProfile.id).where(
            StaffProfile.company_id == principal.company.id,
            StaffProfile.user_id == principal.user.id,
        ))
        if own_profile_id is None:
            return {"visible_staff": 0, "open_tasks": 0, "in_progress_tasks": 0, "completed_tasks": 0, "overdue_tasks": 0}
        staff_query = staff_query.where(StaffProfile.user_id == principal.user.id)
        task_status_query = task_status_query.where(Task.assigned_staff_profile_id == own_profile_id)
        overdue_query = overdue_query.where(Task.assigned_staff_profile_id == own_profile_id)

    status_counts = db.execute(task_status_query.group_by(Task.status)).all()
    overdue_count = db.scalar(overdue_query) or 0
    counts = {name: count for name, count in status_counts}
    return {
        "visible_staff": db.scalar(select(func.count()).select_from(staff_query.subquery())) or 0,
        "open_tasks": counts.get("open", 0),
        "in_progress_tasks": counts.get("in_progress", 0),
        "completed_tasks": counts.get("done", 0),
        "overdue_tasks": overdue_count,
    }


@router.get("/activity")
def office_activity(principal: Principal = Depends(require_roles("owner", "admin", "reviewer")),
                    db: Session = Depends(get_db)):
    rows = db.execute(
        select(AuditEvent, User.display_name)
        .outerjoin(User, User.id == AuditEvent.actor_user_id)
        .where(
            AuditEvent.company_id == principal.company.id,
            AuditEvent.resource_type.in_(("task", "expense", "import", "financial_year", "customer")),
        )
        .order_by(AuditEvent.created_at.desc())
        .limit(20)
    ).all()
    return [{
        "id": str(event.id),
        "action": event.action,
        "resource_type": event.resource_type,
        "resource_id": event.resource_id,
        "actor_name": actor_name or "System",
        "created_at": event.created_at.isoformat() if event.created_at else None,
    } for event, actor_name in rows]


@router.get("/expenses")
def list_expenses(principal: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    query = (
        select(Expense, StaffProfile)
        .outerjoin(StaffProfile, (StaffProfile.id == Expense.staff_profile_id) &
                   (StaffProfile.company_id == Expense.company_id))
        .where(Expense.company_id == principal.company.id)
        .order_by(Expense.expense_date.desc(), Expense.created_at.desc())
    )
    if principal.membership.role == "staff":
        own_profile_id = db.scalar(select(StaffProfile.id).where(
            StaffProfile.company_id == principal.company.id,
            StaffProfile.user_id == principal.user.id,
        ))
        query = query.where(
            (Expense.submitted_by_user_id == principal.user.id) |
            (Expense.staff_profile_id == own_profile_id if own_profile_id else Expense.submitted_by_user_id == principal.user.id)
        )
    rows = db.execute(query).all()
    return [_expense_dict(expense, staff) for expense, staff in rows]


@router.post("/expenses", status_code=status.HTTP_201_CREATED)
def create_expense(payload: ExpenseCreate, request: Request,
                   db: Session = Depends(get_db),
                   principal: Principal = Depends(require_roles("owner", "admin", "reviewer", "staff"))):
    staff_profile_id = payload.staff_profile_id
    if principal.membership.role == "staff":
        own_profile_id = db.scalar(select(StaffProfile.id).where(
            StaffProfile.company_id == principal.company.id,
            StaffProfile.user_id == principal.user.id,
            StaffProfile.is_active.is_(True),
        ))
        if own_profile_id is None:
            raise HTTPException(status_code=422, detail="Your active staff profile is required to submit an expense.")
        if staff_profile_id is not None and staff_profile_id != own_profile_id:
            raise HTTPException(status_code=403, detail="You may submit expenses only for your own staff profile.")
        staff_profile_id = own_profile_id
    elif staff_profile_id is not None:
        staff_exists = db.scalar(select(StaffProfile.id).where(
            StaffProfile.id == staff_profile_id,
            StaffProfile.company_id == principal.company.id,
            StaffProfile.is_active.is_(True),
        ))
        if staff_exists is None:
            raise HTTPException(status_code=422, detail="Expense staff profile is not active in this company.")

    expense = Expense(
        company_id=principal.company.id,
        staff_profile_id=staff_profile_id,
        submitted_by_user_id=principal.user.id,
        category=payload.category,
        description=payload.description.strip(),
        amount=payload.amount,
        expense_date=payload.expense_date,
        status="submitted",
    )
    db.add(expense)
    db.flush()
    _write_audit(db, request, principal, "expense.submitted", "expense", str(expense.id))
    db.commit()
    db.refresh(expense)
    staff = db.scalar(select(StaffProfile).where(
        StaffProfile.id == expense.staff_profile_id,
        StaffProfile.company_id == principal.company.id,
    )) if expense.staff_profile_id else None
    return _expense_dict(expense, staff)


@router.post("/expenses/{expense_id}/decision")
def decide_expense(expense_id: UUID, payload: ExpenseDecision, request: Request,
                   db: Session = Depends(get_db),
                   principal: Principal = Depends(require_roles("owner", "admin", "reviewer"))):
    expense = db.scalar(select(Expense).where(
        Expense.id == expense_id,
        Expense.company_id == principal.company.id,
    ).with_for_update())
    if expense is None:
        raise HTTPException(status_code=404, detail="Expense not found.")
    if expense.status != "submitted":
        raise HTTPException(status_code=409, detail="Only submitted expenses can be reviewed.")
    if expense.submitted_by_user_id == principal.user.id:
        raise HTTPException(status_code=403, detail="You cannot approve or reject your own expense.")

    now = datetime.now(timezone.utc)
    expense.status = "approved" if payload.decision == "approve" else "rejected"
    expense.decision_note = payload.note.strip() if payload.note else None
    if payload.decision == "approve":
        expense.approved_by_user_id = principal.user.id
        expense.approved_at = now
    _write_audit(db, request, principal, f"expense.{expense.status}", "expense", str(expense.id))
    db.commit()
    db.refresh(expense)
    staff = db.scalar(select(StaffProfile).where(
        StaffProfile.id == expense.staff_profile_id,
        StaffProfile.company_id == principal.company.id,
    )) if expense.staff_profile_id else None
    return _expense_dict(expense, staff)

