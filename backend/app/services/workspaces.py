from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Membership, Role, User, Workspace
from app.services.audit import record_user_action
from app.services.auth import AuthContext


def update_workspace(
    db: Session, auth: AuthContext, *, name: str | None, business_instructions: str | None
) -> Workspace:
    workspace = auth.workspace
    requested = {"name": name, "business_instructions": business_instructions}
    changed = [
        field
        for field, value in requested.items()
        if value is not None and value != getattr(workspace, field)
    ]
    if changed:
        for field in changed:
            setattr(workspace, field, requested[field])
        record_user_action(
            db,
            workspace_id=workspace.id,
            user=auth.user,
            action="workspace.updated",
            entity_type="workspace",
            entity_id=workspace.id,
            data={"fields": changed},
        )
        db.commit()
    return workspace


def list_members(db: Session, auth: AuthContext) -> list[tuple[User, Role]]:
    rows = db.execute(
        select(User, Membership.role)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.workspace_id == auth.workspace.id)
        .order_by(Membership.created_at)
    )
    return [(user, role) for user, role in rows]
