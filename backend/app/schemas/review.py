"""Request and response shapes for the approval centre and the audit trail."""

from datetime import datetime
from typing import Annotated, Any, Self
from uuid import UUID

from pydantic import Field

from app.models import ActorType, MessageStatus, ProposalKind, ProposalStatus
from app.schemas.common import RequestModel, ResponseModel, text_field
from app.services.approvals import DeliveryAction, ProposalDetails


class ProposalApproval(RequestModel):
    version: int


class ProposalRejection(RequestModel):
    version: int
    note: Annotated[str, text_field(1000)] | None = None


class ProposalEdit(RequestModel):
    version: int
    # Which fields are allowed, and their rules, depend on the kind of proposal.
    changes: Annotated[dict[str, Any], Field(min_length=1, max_length=10)]


class DeliveryDecision(RequestModel):
    action: DeliveryAction


class ProposalEnquiry(ResponseModel):
    id: UUID
    subject: str
    body: str
    customer_name: str | None


class DeliveryOut(ResponseModel):
    status: MessageStatus
    attempts: int
    sent_at: datetime | None
    # "file" means it was saved locally and never reached the customer.
    delivered_via: str | None
    error_message: str | None


class ProposalOut(ResponseModel):
    id: UUID
    kind: ProposalKind
    status: ProposalStatus
    proposed_by: str
    rationale: str
    payload: dict[str, Any]
    original_payload: dict[str, Any]
    version: int
    created_at: datetime
    decided_at: datetime | None
    decided_by_name: str | None = None
    decision_note: str | None
    executed_at: datetime | None
    error_message: str | None
    enquiry: ProposalEnquiry | None = None
    delivery: DeliveryOut | None = None

    @classmethod
    def from_details(cls, details: ProposalDetails) -> Self:
        enquiry, message = details.enquiry, details.message
        return cls.model_validate(details.proposal).model_copy(
            update={
                "decided_by_name": details.decided_by_name,
                "enquiry": ProposalEnquiry.model_validate(enquiry) if enquiry else None,
                "delivery": DeliveryOut.model_validate(message) if message else None,
            }
        )


class ProposalPage(ResponseModel):
    items: list[ProposalOut]
    total: int


class AuditEventOut(ResponseModel):
    id: UUID
    actor_type: ActorType
    actor_name: str
    action: str
    entity_type: str
    entity_id: UUID
    data: dict[str, Any]
    created_at: datetime


class AuditEventPage(ResponseModel):
    items: list[AuditEventOut]
    total: int
