"""What people do with leads and follow-up tasks. Agents use `services/leads.py` instead."""

from typing import Any
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.pages import fetch_page
from app.models import FollowUpTask, Lead, LeadStatus, TaskStatus
from app.services.audit import record_user_action
from app.services.auth import AuthContext


def list_leads(
    db: Session,
    auth: AuthContext,
    *,
    search: str | None,
    status: LeadStatus | None,
    limit: int,
    offset: int,
) -> tuple[list[Lead], int]:
    query = select(Lead).where(Lead.workspace_id == auth.workspace.id)
    if status is not None:
        query = query.where(Lead.status == status)
    if search:
        columns = (Lead.full_name, Lead.email, Lead.phone, Lead.company)
        query = query.where(or_(*(column.icontains(search, autoescape=True) for column in columns)))
    rows, total = fetch_page(db, query, Lead.created_at.desc(), Lead.id, limit=limit, offset=offset)
    return [row[0] for row in rows], total


def get_lead(db: Session, auth: AuthContext, lead_id: UUID, *, lock: bool = False) -> Lead:
    query = select(Lead).where(Lead.id == lead_id, Lead.workspace_id == auth.workspace.id)
    lead = db.scalar(query.with_for_update() if lock else query)
    if lead is None:
        raise AppError(404, "lead_not_found", "This lead does not exist.")
    return lead


def update_lead(db: Session, auth: AuthContext, lead_id: UUID, changes: dict[str, Any]) -> Lead:
    lead = get_lead(db, auth, lead_id, lock=True)
    old_status = lead.status
    changed = sorted(field for field, value in changes.items() if value != getattr(lead, field))
    for field in changed:
        setattr(lead, field, changes[field])
    if "status" in changed:
        _record(
            db,
            auth,
            "lead.status_changed",
            "lead",
            lead.id,
            {"from": old_status, "to": lead.status},
        )
    if others := [field for field in changed if field != "status"]:
        _record(db, auth, "lead.updated", "lead", lead.id, {"fields": others})
    db.commit()
    db.refresh(lead)  # The database sets updated_at.
    return lead


def list_tasks(
    db: Session,
    auth: AuthContext,
    *,
    status: TaskStatus | None,
    enquiry_id: UUID | None,
    lead_id: UUID | None,
    limit: int,
    offset: int,
) -> tuple[list[FollowUpTask], int]:
    query = select(FollowUpTask).where(FollowUpTask.workspace_id == auth.workspace.id)
    if status is not None:
        query = query.where(FollowUpTask.status == status)
    if enquiry_id is not None:
        query = query.where(FollowUpTask.enquiry_id == enquiry_id)
    if lead_id is not None:
        query = query.where(FollowUpTask.lead_id == lead_id)
    rows, total = fetch_page(
        db, query, FollowUpTask.due_at, FollowUpTask.id, limit=limit, offset=offset
    )
    return [row[0] for row in rows], total


def set_task_status(
    db: Session, auth: AuthContext, task_id: UUID, status: TaskStatus
) -> FollowUpTask:
    task = db.scalar(
        select(FollowUpTask)
        .where(FollowUpTask.id == task_id, FollowUpTask.workspace_id == auth.workspace.id)
        .with_for_update()
    )
    if task is None:
        raise AppError(404, "task_not_found", "This task does not exist.")
    if task.status is not status:
        task.status = status
        action = "task.completed" if status is TaskStatus.DONE else "task.reopened"
        _record(db, auth, action, "follow_up_task", task.id, {"title": task.title})
        db.commit()
    return task


def _record(
    db: Session, auth: AuthContext, action: str, entity: str, entity_id: UUID, data: dict[str, Any]
) -> None:
    record_user_action(
        db,
        workspace_id=auth.workspace.id,
        user=auth.user,
        action=action,
        entity_type=entity,
        entity_id=entity_id,
        data=data,
    )
