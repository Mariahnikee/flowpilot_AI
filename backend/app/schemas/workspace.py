from datetime import datetime
from typing import Annotated
from uuid import UUID

from app.models import Role
from app.schemas.common import Email, Name, RequestModel, ResponseModel, text_field


class WorkspaceOut(ResponseModel):
    id: UUID
    name: str
    business_instructions: str


class WorkspaceUpdate(RequestModel):
    """Fields that are left out stay as they are."""

    name: Name | None = None
    business_instructions: Annotated[str, text_field(8000, min_length=0)] | None = None


class MemberOut(ResponseModel):
    id: UUID
    email: str
    full_name: str
    role: Role
    is_active: bool


class MemberUpdate(RequestModel):
    role: Role | None = None
    is_active: bool | None = None


class InvitationCreate(RequestModel):
    email: Email
    role: Role = Role.MEMBER


class InvitationOut(ResponseModel):
    id: UUID
    email: str
    role: Role
    expires_at: datetime


class InvitationCreated(InvitationOut):
    token: str  # Shown once. Only its hash is stored.
