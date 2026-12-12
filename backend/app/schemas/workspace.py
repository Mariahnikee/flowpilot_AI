from typing import Annotated
from uuid import UUID

from app.models import Role
from app.schemas.common import Name, RequestModel, ResponseModel, text_field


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
