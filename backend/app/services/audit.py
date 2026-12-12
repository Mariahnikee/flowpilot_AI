from typing import Any
from uuid import UUID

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
