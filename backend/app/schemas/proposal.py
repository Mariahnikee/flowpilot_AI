"""What each kind of proposal contains. Checked when proposed and again before it runs."""

import re
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, AwareDatetime

from app.models import LeadStatus, ProposalKind
from app.schemas.common import Email, RequestModel, Subject, text_field

# "[Your name]", "{{first_name}}" and "<insert date>" are unfinished text, not a message.
_PLACEHOLDER = re.compile(
    r"\{\{.*?\}\}"
    r"|[\[<](?:your|insert|add|customer|client|company|business|first|last|full|name|date|time)"
    r"\b[^\]>\n]{0,60}[\]>]",
    re.IGNORECASE,
)


def _no_placeholders(text: str) -> str:
    if match := _PLACEHOLDER.search(text):
        raise ValueError(f"contains an unfilled placeholder: {match.group()}")
    return text


def _real_line_breaks(text: str) -> str:
    """Models sometimes write a line break as the two characters \\n, which customers would see."""
    if "\n" in text:
        return text  # It has real ones, so this one was meant.
    return re.sub(r"\\r\\n|\\n", "\n", text).strip()


def _single_line(text: str) -> str:
    """A line break in a subject could smuggle extra headers into an email."""
    if len(text.splitlines()) > 1:
        raise ValueError("must be a single line")
    return text


MessageSubject = Annotated[Subject, AfterValidator(_single_line), AfterValidator(_no_placeholders)]
MessageBody = Annotated[
    str,
    text_field(5000),
    AfterValidator(_real_line_breaks),
    AfterValidator(_no_placeholders),
]


class EmailPayload(RequestModel):
    to_email: Email
    subject: MessageSubject
    body: MessageBody


class FollowUpTaskPayload(RequestModel):
    title: Subject
    notes: Annotated[str, text_field(2000, min_length=0)] = ""
    due_at: AwareDatetime


class LeadStatusPayload(RequestModel):
    lead_id: UUID
    from_status: LeadStatus
    to_status: LeadStatus


ProposalPayload = EmailPayload | FollowUpTaskPayload | LeadStatusPayload

PAYLOAD_TYPES: dict[ProposalKind, type[ProposalPayload]] = {
    ProposalKind.SEND_REPLY: EmailPayload,
    ProposalKind.SEND_FOLLOW_UP: EmailPayload,
    ProposalKind.CREATE_FOLLOW_UP_TASK: FollowUpTaskPayload,
    ProposalKind.UPDATE_LEAD_STATUS: LeadStatusPayload,
}
