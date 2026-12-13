"""Delivers approved emails, each at most once.

A message is marked as being sent before the attempt. If the worker dies in the middle,
nobody can know whether the email left, so it becomes `unknown` and a person decides.
Sending twice by accident is worse than asking.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.clock import database_now
from app.delivery.email import EmailSender, MaybeSent, NotSent, OutgoingEmail
from app.models import MessageStatus, OutboxMessage, Proposal, ProposalStatus, Workspace
from app.services.approvals import settle_enquiry
from app.services.audit import record_system_action

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
FIRST_RETRY_DELAY = timedelta(seconds=30)
# Far longer than the mail timeouts allow, so it only runs out if the worker died.
CLAIM_DURATION = timedelta(minutes=10)
UNKNOWN_MESSAGE = "It is not certain whether this email was sent. Please check before resending."
ACTOR = "Email delivery"


@dataclass(frozen=True)
class Delivery:
    message_id: UUID
    proposal_id: UUID
    # Identifies this attempt. A worker whose claim was replaced cannot change the result.
    locked_until: datetime
    email: OutgoingEmail


def deliver_next(sessions: sessionmaker[Session], sender: EmailSender) -> bool:
    """Sends one waiting email if there is one. Returns whether there was."""
    with sessions() as db:
        delivery = claim_next(db)
    if delivery is None:
        return False

    status, error, retryable = MessageStatus.SENT, None, False
    try:
        sender.send(delivery.email)
    except NotSent as exc:
        status, error, retryable = MessageStatus.FAILED, str(exc), exc.retryable
    except MaybeSent:
        status, error = MessageStatus.UNKNOWN, UNKNOWN_MESSAGE
    except Exception as exc:
        # A sender should never raise this. Assume the worst: it may have been sent.
        logger.error("unexpected_sender_error", extra={"error_type": type(exc).__name__})
        status, error = MessageStatus.UNKNOWN, UNKNOWN_MESSAGE

    with sessions() as db:
        finish(db, delivery, status, via=sender.name, error=error, retryable=retryable)
    return True


def claim_next(db: Session) -> Delivery | None:
    while True:
        now = database_now(db)
        message = db.scalar(
            select(OutboxMessage)
            .join(Proposal, Proposal.id == OutboxMessage.proposal_id)
            .where(
                or_(
                    (OutboxMessage.status == MessageStatus.QUEUED)
                    & (OutboxMessage.available_at <= now),
                    (OutboxMessage.status == MessageStatus.SENDING)
                    & (OutboxMessage.locked_until < now),
                ),
                # Checked again here: nothing leaves without a recorded approval.
                Proposal.status == ProposalStatus.APPROVED,
                Proposal.decided_by_id.is_not(None),
            )
            .order_by(OutboxMessage.available_at)
            .limit(1)
            .with_for_update(of=OutboxMessage, skip_locked=True)
        )
        if message is None:
            db.rollback()
            return None

        if message.status is MessageStatus.SENDING and message.locked_until:
            logger.warning("delivery_interrupted", extra={"message_id": message.id})
            interrupted = _describe(db, message, message.locked_until)
            db.rollback()  # `finish` takes its locks in its own order.
            finish(db, interrupted, MessageStatus.UNKNOWN, error=UNKNOWN_MESSAGE)
            continue

        message.status = MessageStatus.SENDING
        message.attempts += 1
        message.locked_until = now + CLAIM_DURATION
        delivery = _describe(db, message, message.locked_until)
        db.commit()
        return delivery


def finish(
    db: Session,
    delivery: Delivery,
    status: MessageStatus,
    *,
    via: str | None = None,
    error: str | None = None,
    retryable: bool = False,
) -> bool:
    """Records the result. Returns False if this attempt no longer owns the message."""
    proposal = db.get_one(Proposal, delivery.proposal_id, with_for_update=True)
    message = db.scalar(
        select(OutboxMessage)
        .where(
            OutboxMessage.id == delivery.message_id,
            OutboxMessage.locked_until == delivery.locked_until,
            # A slow worker may still settle a message that was given up as unknown.
            OutboxMessage.status.in_([MessageStatus.SENDING, MessageStatus.UNKNOWN]),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if message is None:
        logger.warning("delivery_claim_lost", extra={"message_id": delivery.message_id})
        db.rollback()
        return False

    now = database_now(db)
    details = {"message_id": message.id, "attempt": message.attempts}
    message.error_message = error
    if retryable and message.attempts < MAX_ATTEMPTS:
        message.status = MessageStatus.QUEUED
        message.available_at = now + FIRST_RETRY_DELAY * 3 ** (message.attempts - 1)
        message.locked_until = None
        db.commit()
        logger.warning("delivery_retry_scheduled", extra=details)
        return True

    message.status = status
    if status is MessageStatus.SENT:
        message.sent_at = now
        message.delivered_via = via
        proposal.status = ProposalStatus.EXECUTED
        proposal.executed_at = now
        proposal.error_message = None
    else:
        proposal.status = ProposalStatus.FAILED
        proposal.error_message = error
    record_system_action(
        db,
        workspace_id=proposal.workspace_id,
        actor_name=ACTOR,
        action=f"email.{status}",
        entity_type="proposal",
        entity_id=proposal.id,
        data={"attempts": message.attempts, "via": via},
    )
    settle_enquiry(db, proposal)
    db.commit()
    logger.info("delivery_finished", extra=details | {"outcome": status})
    return True


def _describe(db: Session, message: OutboxMessage, locked_until: datetime) -> Delivery:
    return Delivery(
        message_id=message.id,
        proposal_id=message.proposal_id,
        locked_until=locked_until,
        email=OutgoingEmail(
            id=message.id,
            sender_name=db.get_one(Workspace, message.workspace_id).name,
            to_email=message.to_email,
            subject=message.subject,
            body=message.body,
        ),
    )
