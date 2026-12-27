from datetime import date, datetime, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import Principal, get_current_principal, require_roles
from ..models import AuditEvent, StaffProfile, Task, User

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
def list_staff(principal: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    query = select(StaffProfile).where(
        StaffProfile.company_id == principal.company.id,
        StaffProfile.is_active.is_(True),
    ).order_by(StaffProfile.full_name)
    if principal.membership.role == "staff":
        query = query.where(StaffProfile.user_id == principal.user.id)
    profiles = db.scalars(query).all()
    return [{
        "id": str(p.id),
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
    task_query = select(Task).where(Task.company_id == principal.company.id)
    staff_query = select(StaffProfile).where(
        StaffProfile.company_id == principal.company.id,
        StaffProfile.is_active.is_(True),
    )
    if principal.membership.role == "staff":
        own_profile_id = db.scalar(select(StaffProfile.id).where(
            StaffProfile.company_id == principal.company.id,
            StaffProfile.user_id == principal.user.id,
        ))
        if own_profile_id is None:
            return {"visible_staff": 0, "open_tasks": 0, "in_progress_tasks": 0, "completed_tasks": 0, "overdue_tasks": 0}
        task_query = task_query.where(Task.assigned_staff_profile_id == own_profile_id)
        staff_query = staff_query.where(StaffProfile.user_id == principal.user.id)
    status_counts = db.execute(
        select(Task.status, func.count(Task.id))
        .where(Task.company_id == principal.company.id)
        .group_by(Task.status)
    ).all() if principal.membership.role != "staff" else db.execute(
        select(Task.status, func.count(Task.id))
        .where(Task.company_id == principal.company.id, Task.assigned_staff_profile_id == own_profile_id)
        .group_by(Task.status)
    ).all()
    today = date.today()
    overdue = db.scalar(
        select(func.count(Task.id))
        .where(Task.company_id == principal.company.id, Task.due_date < today, Task.status.in_(("open", "in_progress")))
        .where(Task.assigned_staff_profile_id == own_profile_id) if principal.membership.role == "staff" else
        select(func.count(Task.id))
        .where(Task.company_id == principal.company.id, Task.due_date < today, Task.status.in_(("open", "in_progress")))
    ) or 0
    counts = {name: count for name, count in status_counts}
    return {
        "visible_staff": db.scalar(select(func.count()).select_from(staff_query.subquery())) or 0,
        "open_tasks": counts.get("open", 0),
        "in_progress_tasks": counts.get("in_progress", 0),
        "completed_tasks": counts.get("done", 0),
        "overdue_tasks": overdue,
    }


@router.get("/activity")
def office_activity(principal: Principal = Depends(require_roles("owner", "admin", "reviewer")),
                    db: Session = Depends(get_db)):
    rows = db.execute(
        select(AuditEvent, User.display_name)
        .outerjoin(User, User.id == AuditEvent.actor_user_id)
        .where(
            AuditEvent.company_id == principal.company.id,
            AuditEvent.resource_type == "task",
        )
        .order_by(AuditEvent.created_at.desc())
        .limit(20)
    ).all()
    return [{
        "id": str(event.id),
        "action": event.action,
        "resource_id": event.resource_id,
        "actor_name": actor_name or "System",
        "created_at": event.created_at.isoformat() if event.created_at else None,
    } for event, actor_name in rows]
