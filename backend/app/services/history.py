from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Enquiry, FollowUpTask, Proposal, WorkflowRun

LIMIT = 10


def get_history(db: Session, enquiry: Enquiry) -> dict[str, Any]:
    """What has happened with this enquiry, and with the same lead's other enquiries."""
    same_customer = [Enquiry.id == enquiry.id]
    if enquiry.lead_id is not None:
        same_customer.append(Enquiry.lead_id == enquiry.lead_id)
    enquiries = list(
        db.scalars(
            select(Enquiry)
            .where(Enquiry.workspace_id == enquiry.workspace_id, or_(*same_customer))
            .order_by(Enquiry.created_at.desc())
            .limit(LIMIT)
        )
    )
    ids = [item.id for item in enquiries]
    runs = db.scalars(
        select(WorkflowRun)
        .where(WorkflowRun.enquiry_id.in_(ids))
        .order_by(WorkflowRun.created_at.desc())
        .limit(LIMIT)
    )
    proposals = db.scalars(
        select(Proposal)
        .where(Proposal.enquiry_id.in_(ids))
        .order_by(Proposal.created_at.desc())
        .limit(LIMIT)
    )
    tasks = db.scalars(
        select(FollowUpTask)
        .where(FollowUpTask.enquiry_id.in_(ids))
        .order_by(FollowUpTask.due_at)
        .limit(LIMIT)
    )
    return {
        "enquiries": [
            {
                "is_current": item.id == enquiry.id,
                "subject": item.subject,
                "status": item.status,
                "category": item.category,
                "received_at": item.created_at.isoformat(),
            }
            for item in enquiries
        ],
        "workflow_runs": [
            {
                "status": run.status,
                "created_at": run.created_at.isoformat(),
                "error": run.error_code,
            }
            for run in runs
        ],
        "proposals": [
            {
                "kind": item.kind,
                "status": item.status,
                "created_at": item.created_at.isoformat(),
                "decision_note": item.decision_note,
            }
            for item in proposals
        ],
        "follow_up_tasks": [
            {"title": task.title, "status": task.status, "due_at": task.due_at.isoformat()}
            for task in tasks
        ],
    }
