from uuid import UUID

from fastapi import APIRouter

from app.api.deps import AdminDep, AuthDep
from app.db.session import SessionDep
from app.models import Role, User
from app.schemas.workspace import (
    InvitationCreate,
    InvitationCreated,
    InvitationOut,
    MemberOut,
    MemberUpdate,
    WorkspaceOut,
    WorkspaceUpdate,
)
from app.services import team, workspaces

router = APIRouter(prefix="/workspace", tags=["workspace"])


@router.get("")
def get_workspace(auth: AuthDep) -> WorkspaceOut:
    return WorkspaceOut.model_validate(auth.workspace)


@router.patch("", summary="Update the workspace (owner or admin)")
def update_workspace(body: WorkspaceUpdate, auth: AdminDep, db: SessionDep) -> WorkspaceOut:
    return WorkspaceOut.model_validate(workspaces.update_workspace(db, auth, **body.model_dump()))


@router.get("/members")
def list_members(auth: AuthDep, db: SessionDep) -> list[MemberOut]:
    return [_member(user, role) for user, role in workspaces.list_members(db, auth)]


@router.patch("/members/{user_id}", summary="Change a role, or turn access off or on")
def update_member(user_id: UUID, body: MemberUpdate, auth: AdminDep, db: SessionDep) -> MemberOut:
    return _member(*team.update_member(db, auth, user_id, **body.model_dump()))


@router.get("/invitations")
def list_invitations(auth: AdminDep, db: SessionDep) -> list[InvitationOut]:
    return [InvitationOut.model_validate(item) for item in team.list_invitations(db, auth)]


@router.post("/invitations", status_code=201)
def invite(body: InvitationCreate, auth: AdminDep, db: SessionDep) -> InvitationCreated:
    """Returns a token to share with the person. It is not emailed and not shown again."""
    invitation, token = team.invite(db, auth, email=body.email, role=body.role)
    return InvitationCreated(
        id=invitation.id,
        email=invitation.email,
        role=invitation.role,
        expires_at=invitation.expires_at,
        token=token,
    )


@router.delete("/invitations/{invitation_id}", status_code=204)
def cancel_invitation(invitation_id: UUID, auth: AdminDep, db: SessionDep) -> None:
    team.cancel_invitation(db, auth, invitation_id)


def _member(user: User, role: Role) -> MemberOut:
    return MemberOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=role,
        is_active=user.is_active,
    )
