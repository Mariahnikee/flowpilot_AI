from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import model_validator

from app.models import LeadStatus, TaskStatus
from app.schemas.common import Name, RequestModel, ResponseModel, text_field


class LeadOut(ResponseModel):
    id: UUID
    full_name: str
    email: str | None
    phone: str | None
    company: str | None
    status: LeadStatus
    notes: str
    created_at: datetime
    updated_at: datetime


class LeadPage(ResponseModel):
    items: list[LeadOut]
    total: int


class LeadUpdate(RequestModel):
    """Fields that are left out stay as they are. A company of null clears it."""

    full_name: Name | None = None
    company: Name | None = None
    status: LeadStatus | None = None
    notes: Annotated[str, text_field(10_000, min_length=0)] | None = None

    @model_validator(mode="before")
    @classmethod
    def only_company_may_be_cleared(cls, data: Any) -> Any:
        if isinstance(data, dict):
            for field in ("full_name", "status", "notes"):
                if field in data and data[field] is None:
                    raise ValueError(f"{field} cannot be null")
        return data


class TaskOut(ResponseModel):
    id: UUID
    enquiry_id: UUID | None
    lead_id: UUID | None
    title: str
    notes: str
    due_at: datetime
    status: TaskStatus
    created_at: datetime


class TaskPage(ResponseModel):
    items: list[TaskOut]
    total: int


class TaskUpdate(RequestModel):
    status: TaskStatus
