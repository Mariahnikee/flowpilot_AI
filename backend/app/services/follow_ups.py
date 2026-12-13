from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import ColumnElement, case, exists, func, literal, select
from sqlalchemy.orm import Session

from app.models import (
    Enquiry,
    EnquiryCategory,
    EnquiryStatus,
    Level,
    MessageStatus,
    OutboxMessage,
    Proposal,
)

# How long a customer should wait for a first answer.
RESPONSE_TARGETS = {
    Level.HIGH: timedelta(hours=4),
    Level.MEDIUM: timedelta(hours=24),
    Level.LOW: timedelta(hours=72),
}
UNCLASSIFIED_TARGET = RESPONSE_TARGETS[Level.MEDIUM]


@dataclass(frozen=True)
class Timing:
    due_at: datetime
    answered_at: datetime | None
    is_overdue: bool


def _answered() -> ColumnElement[bool]:
    return exists().where(
        OutboxMessage.proposal_id == Proposal.id,
        Proposal.enquiry_id == Enquiry.id,
        OutboxMessage.status == MessageStatus.SENT,
    )


def list_overdue(
    db: Session,
    workspace_id: UUID | None,
    *,
    only: Sequence[ColumnElement[bool]] = (),
    now: datetime | None = None,
    limit: int = 100,
) -> list[Enquiry]:
    """Open enquiries past their response target with nothing sent, longest wait first.

    A workspace of None means all of them. Only the worker's scan should ask for that.

    Decided in SQL, not by a model: whether something is late is a fact, not a judgement.
    """
    target = case(
        *(
            (Enquiry.priority == level, literal(limit_))
            for level, limit_ in RESPONSE_TARGETS.items()
        ),
        else_=literal(UNCLASSIFIED_TARGET),
    )
    return list(
        db.scalars(
            select(Enquiry)
            .where(
                *([Enquiry.workspace_id == workspace_id] if workspace_id else []),
                *only,
                Enquiry.status != EnquiryStatus.COMPLETED,
                Enquiry.category.is_distinct_from(EnquiryCategory.SPAM),
                Enquiry.created_at + target < (now or datetime.now(UTC)),
                ~_answered(),
            )
            .order_by(Enquiry.created_at)
            .limit(limit)
        )
    )


def get_timing(db: Session, enquiry: Enquiry, *, now: datetime | None = None) -> Timing:
    answered_at = db.scalar(
        select(func.min(OutboxMessage.sent_at))
        .join(Proposal, Proposal.id == OutboxMessage.proposal_id)
        .where(Proposal.enquiry_id == enquiry.id, OutboxMessage.status == MessageStatus.SENT)
    )
    target = RESPONSE_TARGETS[enquiry.priority] if enquiry.priority else UNCLASSIFIED_TARGET
    due_at = enquiry.created_at + target
    is_open = enquiry.status != EnquiryStatus.COMPLETED and enquiry.category != EnquiryCategory.SPAM
    return Timing(
        due_at=due_at,
        answered_at=answered_at,
        is_overdue=is_open and answered_at is None and due_at < (now or datetime.now(UTC)),
    )
