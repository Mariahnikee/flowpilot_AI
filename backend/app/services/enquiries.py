from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Enquiry, EnquiryChannel, EnquiryStatus
from app.services.audit import record_user_action
from app.services.auth import AuthContext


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
    db.commit()
    return enquiry


def list_enquiries(
    db: Session, auth: AuthContext, *, status: EnquiryStatus | None, limit: int, offset: int
) -> tuple[list[Enquiry], int]:
    where = [Enquiry.workspace_id == auth.workspace.id]
    if status is not None:
        where.append(Enquiry.status == status)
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
