from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import ActorType, AuditEvent, User


def record_user_action(
    db: Session,
    *,
    workspace_id: UUID,
    user: User,
    action: str,
    entity_type: str,
    entity_id: UUID,
    data: dict[str, Any] | None = None,
) -> None:
    """Adds the event to the current transaction, so it commits or fails with the change."""
    db.add(
        AuditEvent(
            workspace_id=workspace_id,
            actor_type=ActorType.USER,
            actor_user_id=user.id,
            actor_name=user.full_name,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            data=data or {},
        )
    )


def record_agent_action(
    db: Session,
    *,
    workspace_id: UUID,
    agent_name: str,
    action: str,
    entity_type: str,
    entity_id: UUID,
    data: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditEvent(
            workspace_id=workspace_id,
            actor_type=ActorType.AGENT,
            actor_name=agent_name,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            data=data or {},
        )
    )


def record_system_action(
    db: Session,
    *,
    workspace_id: UUID,
    actor_name: str,
    action: str,
    entity_type: str,
    entity_id: UUID,
    data: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditEvent(
            workspace_id=workspace_id,
            actor_type=ActorType.SYSTEM,
            actor_name=actor_name,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            data=data or {},
        )
    )


def list_events(
    db: Session,
    workspace_id: UUID,
    *,
    entity_type: str | None,
    entity_id: UUID | None,
    limit: int,
    offset: int,
) -> tuple[list[AuditEvent], int]:
    where = [AuditEvent.workspace_id == workspace_id]
    if entity_type is not None:
        where.append(AuditEvent.entity_type == entity_type)
    if entity_id is not None:
        where.append(AuditEvent.entity_id == entity_id)
    total = db.scalar(select(func.count()).select_from(AuditEvent).where(*where)) or 0
    items = db.scalars(
        select(AuditEvent)
        .where(*where)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id)
        .limit(limit)
        .offset(offset)
    )
    return list(items), total
