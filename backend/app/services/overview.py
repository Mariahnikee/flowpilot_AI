from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Enquiry, Proposal, ProposalStatus, RunStatus, WorkflowRun
from app.services.follow_ups import list_overdue

OVERDUE_SHOWN = 5


@dataclass(frozen=True)
class Overview:
    total_enquiries: int
    processed_enquiries: int
    pending_approvals: int
    delivery_problems: int
    active_workflows: int
    succeeded_workflows: int
    failed_workflows: int
    success_rate: float | None  # None until a workflow has finished.
    overdue: list[Enquiry]


def get_overview(db: Session, workspace_id: UUID) -> Overview:
    run, proposal = WorkflowRun.status, Proposal.status
    active, succeeded, failed, processed = db.execute(
        select(
            func.count().filter(run.in_([RunStatus.QUEUED, RunStatus.RUNNING])),
            func.count().filter(run == RunStatus.SUCCEEDED),
            func.count().filter(run == RunStatus.FAILED),
            # An enquiry that was run twice is still one processed enquiry.
            func.count(WorkflowRun.enquiry_id.distinct()).filter(run == RunStatus.SUCCEEDED),
        ).where(WorkflowRun.workspace_id == workspace_id)
    ).one()
    pending, problems = db.execute(
        select(
            func.count().filter(proposal == ProposalStatus.PENDING),
            func.count().filter(proposal == ProposalStatus.FAILED),
        ).where(Proposal.workspace_id == workspace_id)
    ).one()
    total = db.scalar(
        select(func.count()).select_from(Enquiry).where(Enquiry.workspace_id == workspace_id)
    )
    finished = succeeded + failed
    return Overview(
        total_enquiries=total or 0,
        processed_enquiries=processed,
        pending_approvals=pending,
        delivery_problems=problems,
        active_workflows=active,
        succeeded_workflows=succeeded,
        failed_workflows=failed,
        success_rate=succeeded / finished if finished else None,
        overdue=list_overdue(db, workspace_id, limit=OVERDUE_SHOWN),
    )
