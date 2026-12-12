from fastapi import APIRouter

from app.api.deps import AdminDep, AuthDep
from app.db.session import SessionDep
from app.schemas.workspace import MemberOut, WorkspaceOut, WorkspaceUpdate
from app.services import workspaces

router = APIRouter(prefix="/workspace", tags=["workspace"])


@router.get("")
def get_workspace(auth: AuthDep) -> WorkspaceOut:
    return WorkspaceOut.model_validate(auth.workspace)


@router.patch("", summary="Update the workspace (owner or admin)")
def update_workspace(body: WorkspaceUpdate, auth: AdminDep, db: SessionDep) -> WorkspaceOut:
    return WorkspaceOut.model_validate(workspaces.update_workspace(db, auth, **body.model_dump()))


@router.get("/members")
def list_members(auth: AuthDep, db: SessionDep) -> list[MemberOut]:
    return [
        MemberOut(id=user.id, email=user.email, full_name=user.full_name, role=role)
        for user, role in workspaces.list_members(db, auth)
    ]
