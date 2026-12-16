from uuid import UUID

from fastapi import APIRouter

from app.api.deps import AuthDep, Limit, Offset, Search
from app.db.session import SessionDep
from app.models import LeadStatus, TaskStatus
from app.schemas.crm import LeadOut, LeadPage, LeadUpdate, TaskOut, TaskPage, TaskUpdate
from app.services import crm

router = APIRouter(tags=["leads and tasks"])


@router.get("/leads")
def list_leads(
    auth: AuthDep,
    db: SessionDep,
    search: Search = None,
    status: LeadStatus | None = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> LeadPage:
    items, total = crm.list_leads(
        db, auth, search=search, status=status, limit=limit, offset=offset
    )
    return LeadPage(items=[LeadOut.model_validate(item) for item in items], total=total)


@router.get("/leads/{lead_id}")
def get_lead(lead_id: UUID, auth: AuthDep, db: SessionDep) -> LeadOut:
    return LeadOut.model_validate(crm.get_lead(db, auth, lead_id))


@router.patch("/leads/{lead_id}")
def update_lead(lead_id: UUID, body: LeadUpdate, auth: AuthDep, db: SessionDep) -> LeadOut:
    changes = body.model_dump(exclude_unset=True)
    return LeadOut.model_validate(crm.update_lead(db, auth, lead_id, changes))


@router.get("/tasks")
def list_tasks(
    auth: AuthDep,
    db: SessionDep,
    status: TaskStatus | None = None,
    enquiry_id: UUID | None = None,
    lead_id: UUID | None = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> TaskPage:
    items, total = crm.list_tasks(
        db,
        auth,
        status=status,
        enquiry_id=enquiry_id,
        lead_id=lead_id,
        limit=limit,
        offset=offset,
    )
    return TaskPage(items=[TaskOut.model_validate(item) for item in items], total=total)


@router.patch("/tasks/{task_id}")
def update_task(task_id: UUID, body: TaskUpdate, auth: AuthDep, db: SessionDep) -> TaskOut:
    return TaskOut.model_validate(crm.set_task_status(db, auth, task_id, body.status))
