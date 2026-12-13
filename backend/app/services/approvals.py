"""People's decisions on what agents proposed.

A decision and its effect are saved in one transaction, and the proposal row is locked while
it happens. Two people approving at the same moment therefore cause one action, not two.
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import ColumnElement, exists, func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.clock import database_now
from app.models import (
    Enquiry,
    EnquiryStatus,
    FollowUpTask,
    Lead,
    MessageStatus,
    OutboxMessage,
    Proposal,
    ProposalKind,
    ProposalStatus,
    User,
)
from app.schemas.proposal import (
    PAYLOAD_TYPES,
    EmailPayload,
    FollowUpTaskPayload,
    LeadStatusPayload,
    ProposalPayload,
)
from app.services.audit import record_user_action
from app.services.auth import AuthContext

# What a reviewer may change. The recipient and the lead are fixed by the enquiry.
EDITABLE_FIELDS: dict[ProposalKind, set[str]] = {
    ProposalKind.SEND_REPLY: {"subject", "body"},
    ProposalKind.SEND_FOLLOW_UP: {"subject", "body"},
    ProposalKind.CREATE_FOLLOW_UP_TASK: {"title", "notes", "due_at"},
    ProposalKind.UPDATE_LEAD_STATUS: set(),
}


class DeliveryAction(StrEnum):
    RESEND = "resend"
    CONFIRM_SENT = "confirm_sent"
    DISMISS = "dismiss"


@dataclass(frozen=True)
class ProposalDetails:
    proposal: Proposal
    enquiry: Enquiry | None
    decided_by_name: str | None
    message: OutboxMessage | None


# The enquiry is not finished while it has a proposal in one of these states.
UNSETTLED = (ProposalStatus.PENDING, ProposalStatus.APPROVED, ProposalStatus.FAILED)

_DETAILS = (
    select(Proposal, Enquiry, User.full_name, OutboxMessage)
    .outerjoin(Enquiry, Enquiry.id == Proposal.enquiry_id)
    .outerjoin(User, User.id == Proposal.decided_by_id)
    .outerjoin(OutboxMessage, OutboxMessage.proposal_id == Proposal.id)
)


def has_unsettled_proposals(enquiry_id: UUID) -> ColumnElement[bool]:
    return exists().where(Proposal.enquiry_id == enquiry_id, Proposal.status.in_(UNSETTLED))


def list_proposals(
    db: Session,
    auth: AuthContext,
    *,
    status: ProposalStatus | None,
    enquiry_id: UUID | None,
    limit: int,
    offset: int,
) -> tuple[list[ProposalDetails], int]:
    where = [Proposal.workspace_id == auth.workspace.id]
    if status is not None:
        where.append(Proposal.status == status)
    if enquiry_id is not None:
        where.append(Proposal.enquiry_id == enquiry_id)
    total = db.scalar(select(func.count()).select_from(Proposal).where(*where)) or 0
    # Waiting work is shown oldest first; everything else newest first.
    order = Proposal.created_at
    rows = db.execute(
        _DETAILS.where(*where)
        .order_by(
            order.asc() if status is ProposalStatus.PENDING else order.desc(),
            Proposal.id,
        )
        .limit(limit)
        .offset(offset)
    )
    details = [
        ProposalDetails(proposal, enquiry, name, message)
        for proposal, enquiry, name, message in rows
    ]
    return details, total


def get_details(db: Session, auth: AuthContext, proposal_id: UUID) -> ProposalDetails:
    row = db.execute(
        _DETAILS.where(Proposal.id == proposal_id, Proposal.workspace_id == auth.workspace.id)
    ).one_or_none()
    if row is None:
        raise _not_found()
    proposal, enquiry, name, message = row
    return ProposalDetails(proposal, enquiry, name, message)


def edit(
    db: Session, auth: AuthContext, proposal_id: UUID, *, version: int, changes: dict[str, Any]
) -> None:
    proposal = _lock_pending(db, auth, proposal_id, version)
    if not changes.keys() <= EDITABLE_FIELDS[proposal.kind]:
        raise AppError(422, "not_editable", "Those fields cannot be changed on this proposal.")
    payload = _validate(proposal.kind, proposal.payload | changes).model_dump(mode="json")
    changed = sorted(key for key in payload if payload[key] != proposal.payload.get(key))
    if not changed:
        db.rollback()
        return
    proposal.payload = payload
    proposal.version += 1
    _record(db, auth, proposal, "proposal.edited", {"fields": changed, "version": proposal.version})
    db.commit()


def reject(
    db: Session, auth: AuthContext, proposal_id: UUID, *, version: int, note: str | None
) -> None:
    proposal = _lock_pending(db, auth, proposal_id, version)
    _decide(db, auth, proposal, ProposalStatus.REJECTED, note)
    _record(db, auth, proposal, "proposal.rejected", {"kind": proposal.kind})
    settle_enquiry(db, proposal)
    db.commit()


def approve(db: Session, auth: AuthContext, proposal_id: UUID, *, version: int) -> None:
    proposal = _lock_pending(db, auth, proposal_id, version)
    # What runs is checked again, whatever path it took into the database.
    payload = _validate(proposal.kind, proposal.payload)
    _decide(db, auth, proposal, ProposalStatus.APPROVED, None)
    _record(
        db,
        auth,
        proposal,
        "proposal.approved",
        {"kind": proposal.kind, "version": proposal.version, "edited": proposal.version > 1},
    )
    _EFFECTS[type(payload)](db, auth, proposal, payload)
    settle_enquiry(db, proposal)
    db.commit()


def resolve_delivery(
    db: Session, auth: AuthContext, proposal_id: UUID, action: DeliveryAction
) -> None:
    """Settles an email that failed, or that may or may not have been sent."""
    proposal = _lock(db, auth, proposal_id)
    if proposal.status is not ProposalStatus.FAILED:
        raise AppError(409, "nothing_to_resolve", "This email has no delivery problem.")
    message = db.scalars(
        select(OutboxMessage).where(OutboxMessage.proposal_id == proposal.id).with_for_update()
    ).one()
    was = message.status

    if action is DeliveryAction.RESEND:
        message.status = MessageStatus.QUEUED
        message.available_at = database_now(db)
        message.attempts = 0
        message.locked_until = None
        message.error_message = None
        proposal.status = ProposalStatus.APPROVED
    elif action is DeliveryAction.CONFIRM_SENT:
        if was is not MessageStatus.UNKNOWN:
            raise AppError(409, "was_not_sent", "This email was not sent, so it cannot be.")
        message.status = MessageStatus.SENT
        message.sent_at = proposal.executed_at = database_now(db)
        message.delivered_via = "confirmed_by_person"
        proposal.status = ProposalStatus.EXECUTED
    else:
        _decide(db, auth, proposal, ProposalStatus.REJECTED, "Closed after a delivery problem.")
    if proposal.status is not ProposalStatus.REJECTED:
        proposal.error_message = None
    _record(db, auth, proposal, f"email.{action}", {"was": was})
    settle_enquiry(db, proposal)
    db.commit()


def settle_enquiry(db: Session, proposal: Proposal) -> None:
    """Completes the enquiry once nothing is left to decide, send or sort out."""
    if proposal.enquiry_id is None:
        return
    db.flush()
    # Locked, so that of two decisions at once the later one sees the earlier.
    enquiry = db.get_one(Enquiry, proposal.enquiry_id, with_for_update=True)
    unsettled = db.scalar(select(has_unsettled_proposals(enquiry.id)))
    if enquiry.status is EnquiryStatus.AWAITING_APPROVAL and not unsettled:
        enquiry.status = EnquiryStatus.COMPLETED


# What approving each kind of proposal does. Emails are only queued here: the worker sends
# them, so a slow mail server cannot hold up or undo the decision.


def _queue_email(db: Session, _: AuthContext, proposal: Proposal, payload: EmailPayload) -> None:
    db.add(
        OutboxMessage(
            workspace_id=proposal.workspace_id,
            proposal_id=proposal.id,
            to_email=payload.to_email,
            subject=payload.subject,
            body=payload.body,
        )
    )


def _create_task(
    db: Session, _: AuthContext, proposal: Proposal, payload: FollowUpTaskPayload
) -> None:
    db.add(
        FollowUpTask(
            workspace_id=proposal.workspace_id,
            proposal_id=proposal.id,
            enquiry_id=proposal.enquiry_id,
            lead_id=proposal.lead_id,
            title=payload.title,
            notes=payload.notes,
            due_at=payload.due_at,
        )
    )
    _mark_executed(db, proposal)


def _change_lead_status(
    db: Session, auth: AuthContext, proposal: Proposal, payload: LeadStatusPayload
) -> None:
    lead = db.scalars(
        select(Lead)
        .where(Lead.id == payload.lead_id, Lead.workspace_id == proposal.workspace_id)
        .with_for_update()
    ).one()
    if lead.status is not payload.from_status:
        raise AppError(
            409,
            "lead_changed",
            f"This lead is now {lead.status}, so the suggestion is out of date. Reject it instead.",
        )
    lead.status = payload.to_status
    record_user_action(
        db,
        workspace_id=proposal.workspace_id,
        user=auth.user,
        action="lead.status_changed",
        entity_type="lead",
        entity_id=lead.id,
        data={
            "from": payload.from_status,
            "to": payload.to_status,
            "proposal_id": str(proposal.id),
        },
    )
    _mark_executed(db, proposal)


_EFFECTS: dict[type[ProposalPayload], Callable[[Session, AuthContext, Proposal, Any], None]] = {
    EmailPayload: _queue_email,
    FollowUpTaskPayload: _create_task,
    LeadStatusPayload: _change_lead_status,
}


def _mark_executed(db: Session, proposal: Proposal) -> None:
    proposal.status = ProposalStatus.EXECUTED
    proposal.executed_at = database_now(db)


def _lock(db: Session, auth: AuthContext, proposal_id: UUID) -> Proposal:
    proposal = db.scalar(
        select(Proposal)
        .where(Proposal.id == proposal_id, Proposal.workspace_id == auth.workspace.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if proposal is None:
        raise _not_found()
    return proposal


def _lock_pending(db: Session, auth: AuthContext, proposal_id: UUID, version: int) -> Proposal:
    proposal = _lock(db, auth, proposal_id)
    if proposal.status is not ProposalStatus.PENDING:
        decided_by = db.get_one(User, proposal.decided_by_id).full_name
        decision = "rejected" if proposal.status is ProposalStatus.REJECTED else "approved"
        raise AppError(409, "already_decided", f"{decided_by} already {decision} this.")
    if proposal.version != version:
        raise AppError(
            409, "proposal_changed", "Someone edited this after you opened it. Read it again."
        )
    return proposal


def _decide(
    db: Session, auth: AuthContext, proposal: Proposal, status: ProposalStatus, note: str | None
) -> None:
    proposal.status = status
    proposal.decided_by_id = auth.user.id
    proposal.decided_at = database_now(db)
    proposal.decision_note = note


def _validate(kind: ProposalKind, data: dict[str, Any]) -> ProposalPayload:
    try:
        return PAYLOAD_TYPES[kind].model_validate(data)
    except ValidationError as exc:
        error = exc.errors(include_url=False, include_input=False)[0]
        field = ".".join(str(part) for part in error["loc"])
        raise AppError(422, "invalid_proposal", f"{field}: {error['msg']}") from exc


def _record(
    db: Session, auth: AuthContext, proposal: Proposal, action: str, data: dict[str, Any]
) -> None:
    record_user_action(
        db,
        workspace_id=proposal.workspace_id,
        user=auth.user,
        action=action,
        entity_type="proposal",
        entity_id=proposal.id,
        data=data,
    )


def _not_found() -> AppError:
    return AppError(404, "proposal_not_found", "This proposal does not exist.")
