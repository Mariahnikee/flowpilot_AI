from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.deps import AuthDep
from app.db.session import SessionDep
from app.schemas.review import AuditEventOut, AuditEventPage
from app.services import audit

router = APIRouter(prefix="/audit-events", tags=["audit"])


@router.get("")
def list_audit_events(
    auth: AuthDep,
    db: SessionDep,
    entity_type: Annotated[str | None, Query(max_length=40)] = None,
    entity_id: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> AuditEventPage:
    """Who did what and when, newest first. There is no way to change it."""
    items, total = audit.list_events(
        db,
        auth.workspace.id,
        entity_type=entity_type,
        entity_id=entity_id,
        limit=limit,
        offset=offset,
    )
    return AuditEventPage(items=[AuditEventOut.model_validate(item) for item in items], total=total)
