from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Enquiry, Proposal, ProposalKind, ProposalStatus
from app.schemas.proposal import PAYLOAD_TYPES, ProposalPayload
from app.services.audit import record_agent_action


def propose(
    db: Session,
    enquiry: Enquiry,
    *,
    workflow_run_id: UUID,
    kind: ProposalKind,
    payload: ProposalPayload,
    rationale: str,
    agent_name: str,
) -> tuple[Proposal, bool]:
    """Saves an action for review. It does nothing else: no email, no task, no change.

    Returns (proposal, created). A retried run, or a second run while a draft is still
    waiting, gets the existing proposal back.
    """
    if not isinstance(payload, PAYLOAD_TYPES[kind]):
        raise TypeError(f"{type(payload).__name__} is not the payload for {kind}")

    dedupe_key = f"{workflow_run_id}:{kind}"
    already_proposed = (
        select(Proposal)
        .where(
            Proposal.workspace_id == enquiry.workspace_id,
            or_(
                Proposal.dedupe_key == dedupe_key,
                (Proposal.enquiry_id == enquiry.id)
                & (Proposal.kind == kind)
                & (Proposal.status == ProposalStatus.PENDING),
            ),
        )
        .order_by(Proposal.created_at)
        .limit(1)
    )
    if (existing := db.scalar(already_proposed)) is not None:
        return existing, False

    data = payload.model_dump(mode="json")
    proposal = Proposal(
        workspace_id=enquiry.workspace_id,
        workflow_run_id=workflow_run_id,
        enquiry_id=enquiry.id,
        lead_id=enquiry.lead_id,
        kind=kind,
        proposed_by=agent_name,
        rationale=rationale,
        payload=data,
        original_payload=data,
        dedupe_key=dedupe_key,
    )
    try:
        with db.begin_nested():
            db.add(proposal)
    except IntegrityError:
        # A parallel call got there first; the unique indexes allow only one.
        return db.scalars(already_proposed).one(), False

    record_agent_action(
        db,
        workspace_id=enquiry.workspace_id,
        agent_name=agent_name,
        action="proposal.created",
        entity_type="proposal",
        entity_id=proposal.id,
        data={"kind": kind},
    )
    return proposal, True
