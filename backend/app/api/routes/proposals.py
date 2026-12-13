from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.deps import AdminDep, AuthDep
from app.db.session import SessionDep
from app.models import ProposalStatus
from app.schemas.review import (
    DeliveryDecision,
    ProposalApproval,
    ProposalEdit,
    ProposalOut,
    ProposalPage,
    ProposalRejection,
)
from app.services import approvals
from app.services.auth import AuthContext

router = APIRouter(prefix="/proposals", tags=["proposals"])


def _show(db: SessionDep, auth: AuthContext, proposal_id: UUID) -> ProposalOut:
    return ProposalOut.from_details(approvals.get_details(db, auth, proposal_id))


@router.get("")
def list_proposals(
    auth: AuthDep,
    db: SessionDep,
    status: ProposalStatus | None = None,
    enquiry_id: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> ProposalPage:
    items, total = approvals.list_proposals(
        db, auth, status=status, enquiry_id=enquiry_id, limit=limit, offset=offset
    )
    return ProposalPage(items=[ProposalOut.from_details(item) for item in items], total=total)


@router.get("/{proposal_id}")
def get_proposal(proposal_id: UUID, auth: AuthDep, db: SessionDep) -> ProposalOut:
    return _show(db, auth, proposal_id)


@router.patch("/{proposal_id}")
def edit_proposal(
    proposal_id: UUID, body: ProposalEdit, auth: AuthDep, db: SessionDep
) -> ProposalOut:
    """Any member may improve a draft. Only owners and admins may decide on it."""
    approvals.edit(db, auth, proposal_id, version=body.version, changes=body.changes)
    return _show(db, auth, proposal_id)


@router.post("/{proposal_id}/approve")
def approve_proposal(
    proposal_id: UUID, body: ProposalApproval, auth: AdminDep, db: SessionDep
) -> ProposalOut:
    """Approves exactly the version the reviewer read, and carries it out."""
    approvals.approve(db, auth, proposal_id, version=body.version)
    return _show(db, auth, proposal_id)


@router.post("/{proposal_id}/reject")
def reject_proposal(
    proposal_id: UUID, body: ProposalRejection, auth: AdminDep, db: SessionDep
) -> ProposalOut:
    approvals.reject(db, auth, proposal_id, version=body.version, note=body.note)
    return _show(db, auth, proposal_id)


@router.post("/{proposal_id}/delivery")
def resolve_delivery(
    proposal_id: UUID, body: DeliveryDecision, auth: AdminDep, db: SessionDep
) -> ProposalOut:
    """For an email that failed or may not have arrived: resend, confirm or dismiss it."""
    approvals.resolve_delivery(db, auth, proposal_id, body.action)
    return _show(db, auth, proposal_id)
