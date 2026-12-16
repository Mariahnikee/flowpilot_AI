from uuid import UUID

from fastapi import APIRouter

from app.api.deps import AuthDep, Limit, Offset, Search
from app.db.session import SessionDep
from app.models import EnquiryStatus
from app.schemas.enquiry import EnquiryCreate, EnquiryOut, EnquiryPage, WorkflowRunOut
from app.services import enquiries

router = APIRouter(prefix="/enquiries", tags=["enquiries"])


@router.post("", status_code=201)
def create_enquiry(body: EnquiryCreate, auth: AuthDep, db: SessionDep) -> EnquiryOut:
    return EnquiryOut.model_validate(enquiries.create_enquiry(db, auth, **body.model_dump()))


@router.get("")
def list_enquiries(
    auth: AuthDep,
    db: SessionDep,
    status: EnquiryStatus | None = None,
    search: Search = None,
    lead_id: UUID | None = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> EnquiryPage:
    items, total = enquiries.list_enquiries(
        db, auth, status=status, search=search, lead_id=lead_id, limit=limit, offset=offset
    )
    return EnquiryPage(items=[EnquiryOut.model_validate(item) for item in items], total=total)


@router.get("/{enquiry_id}")
def get_enquiry(enquiry_id: UUID, auth: AuthDep, db: SessionDep) -> EnquiryOut:
    return EnquiryOut.model_validate(enquiries.get_enquiry(db, auth, enquiry_id))


@router.post("/{enquiry_id}/process", status_code=202)
def process_enquiry(enquiry_id: UUID, auth: AuthDep, db: SessionDep) -> WorkflowRunOut:
    """Queues a new, failed or finished enquiry. The worker picks it up."""
    return WorkflowRunOut.model_validate(enquiries.start_processing(db, auth, enquiry_id))
