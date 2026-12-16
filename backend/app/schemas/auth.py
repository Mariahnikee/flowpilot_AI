from typing import Annotated
from uuid import UUID

from pydantic import StringConstraints

from app.models import Role
from app.schemas.common import Email, Name, RequestModel, ResponseModel

# Length beats composition rules. The maximum stops very long inputs tying up the hasher.
NewPassword = Annotated[str, StringConstraints(min_length=12, max_length=128)]


class RegisterRequest(RequestModel):
    email: Email
    password: NewPassword
    full_name: Name
    workspace_name: Name


class LoginRequest(RequestModel):
    email: Email
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


InvitationToken = Annotated[str, StringConstraints(min_length=20, max_length=200)]


class InvitationLookup(RequestModel):
    token: InvitationToken


class InvitationDetails(ResponseModel):
    email: str
    workspace_name: str


class InvitationAccept(RequestModel):
    token: InvitationToken
    full_name: Name
    password: NewPassword


class UserOut(ResponseModel):
    id: UUID
    email: str
    full_name: str


class WorkspaceSummary(ResponseModel):
    id: UUID
    name: str


class MeResponse(ResponseModel):
    user: UserOut
    workspace: WorkspaceSummary
    role: Role
