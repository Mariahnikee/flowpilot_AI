from app.schemas.common import ResponseModel
from app.schemas.enquiry import EnquiryOut


class OverviewOut(ResponseModel):
    total_enquiries: int
    processed_enquiries: int
    pending_approvals: int
    delivery_problems: int
    active_workflows: int
    succeeded_workflows: int
    failed_workflows: int
    success_rate: float | None
    overdue: list[EnquiryOut]


class WorkerStatusOut(ResponseModel):
    is_online: bool
    # "file" means approved emails are saved locally and never reach customers.
    email_backend: str | None
    ai_model: str | None
