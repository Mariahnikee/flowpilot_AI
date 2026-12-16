from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.models import Enquiry, EnquiryChannel, EnquiryStatus, WorkflowRun
from app.services.audit import record_user_action
from app.services.auth import AuthContext
from app.workflows import queue


def create_enquiry(
    db: Session,
    auth: AuthContext,
    *,
    channel: EnquiryChannel,
    subject: str,
    body: str,
    customer_name: str | None,
    customer_email: str | None,
    customer_phone: str | None,
) -> Enquiry:
    enquiry = Enquiry(
        workspace_id=auth.workspace.id,
        created_by_id=auth.user.id,
        channel=channel,
        subject=subject,
        body=body,
        customer_name=customer_name,
        customer_email=customer_email,
        customer_phone=customer_phone,
    )
    db.add(enquiry)
    db.flush()
    record_user_action(
        db,
        workspace_id=auth.workspace.id,
        user=auth.user,
        action="enquiry.created",
        entity_type="enquiry",
        entity_id=enquiry.id,
    )
    # Over the daily limit the enquiry is still saved, and can be processed later.
    queue.enqueue(db, enquiry, daily_limit=get_settings().workflow_daily_limit)
    db.commit()
    return enquiry


def start_processing(db: Session, auth: AuthContext, enquiry_id: UUID) -> WorkflowRun:
    """Processes an enquiry that is new, failed, or finished.

    A finished one can be run again, for example to get a new draft after rejecting one.
    """
    enquiry = get_enquiry(db, auth, enquiry_id)
    if enquiry.status in (EnquiryStatus.PROCESSING, EnquiryStatus.AWAITING_APPROVAL):
        raise AppError(409, "in_progress", "This enquiry is still being dealt with.")
    run = queue.enqueue(db, enquiry, daily_limit=get_settings().workflow_daily_limit)
    if run is None:
        raise AppError(
            409, "cannot_start", "This enquiry is already queued, or today's limit was reached."
        )
    enquiry.status = EnquiryStatus.RECEIVED
    record_user_action(
        db,
        workspace_id=auth.workspace.id,
        user=auth.user,
        action="enquiry.processing_requested",
        entity_type="enquiry",
        entity_id=enquiry.id,
    )
    db.commit()
    return run


def list_enquiries(
    db: Session,
    auth: AuthContext,
    *,
    status: EnquiryStatus | None,
    search: str | None,
    lead_id: UUID | None,
    limit: int,
    offset: int,
) -> tuple[list[Enquiry], int]:
    where = [Enquiry.workspace_id == auth.workspace.id]
    if status is not None:
        where.append(Enquiry.status == status)
    if lead_id is not None:
        where.append(Enquiry.lead_id == lead_id)
    if search:
        columns = (Enquiry.subject, Enquiry.customer_name, Enquiry.customer_email)
        where.append(or_(*(column.icontains(search, autoescape=True) for column in columns)))
    total = db.scalar(select(func.count()).select_from(Enquiry).where(*where)) or 0
    items = db.scalars(
        select(Enquiry)
        .where(*where)
        .order_by(Enquiry.created_at.desc(), Enquiry.id)
        .limit(limit)
        .offset(offset)
    )
    return list(items), total


def get_enquiry(db: Session, auth: AuthContext, enquiry_id: UUID) -> Enquiry:
    enquiry = db.scalar(
        select(Enquiry).where(Enquiry.id == enquiry_id, Enquiry.workspace_id == auth.workspace.id)
    )
    if enquiry is None:
        # Same answer for "does not exist" and "belongs to someone else".
        raise AppError(404, "enquiry_not_found", "This enquiry does not exist.")
    return enquiry
