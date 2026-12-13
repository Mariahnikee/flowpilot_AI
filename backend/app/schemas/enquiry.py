from datetime import datetime
from typing import Annotated
from uuid import UUID

from app.models import EnquiryCategory, EnquiryChannel, EnquiryStatus, Level, RunStatus
from app.schemas.common import Email, Name, Phone, RequestModel, ResponseModel, Subject, text_field


class EnquiryCreate(RequestModel):
    channel: EnquiryChannel = EnquiryChannel.OTHER
    subject: Subject
    body: Annotated[str, text_field(10_000)]
    customer_name: Name | None = None
    customer_email: Email | None = None
    customer_phone: Phone | None = None


class EnquiryOut(ResponseModel):
    id: UUID
    channel: EnquiryChannel
    status: EnquiryStatus
    subject: str
    body: str
    customer_name: str | None
    customer_email: str | None
    customer_phone: str | None
    lead_id: UUID | None
    category: EnquiryCategory | None
    intent: str | None
    urgency: Level | None
    priority: Level | None
    created_at: datetime


class EnquiryPage(ResponseModel):
    items: list[EnquiryOut]
    total: int


class WorkflowRunOut(ResponseModel):
    id: UUID
    enquiry_id: UUID
    status: RunStatus
    created_at: datetime
