from pydantic import TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from app.models import Enquiry, EnquiryCategory, Level
from app.schemas.common import Email, Name, Phone
from app.services.audit import record_agent_action

_VALIDATORS: dict[str, TypeAdapter[str]] = {
    "customer_name": TypeAdapter(Name),
    "customer_email": TypeAdapter(Email),
    "customer_phone": TypeAdapter(Phone),
}


def save_classification(
    db: Session,
    enquiry: Enquiry,
    *,
    category: EnquiryCategory,
    intent: str,
    urgency: Level,
    priority: Level,
    contact: dict[str, str | None],
    agent_name: str,
) -> None:
    """Saves the result. Contact details only fill gaps: what a form captured is kept."""
    enquiry.category = category
    enquiry.intent = intent[:300]
    enquiry.urgency = urgency
    enquiry.priority = priority
    filled = []
    for field, value in contact.items():
        if not value or getattr(enquiry, field):
            continue
        try:
            setattr(enquiry, field, _VALIDATORS[field].validate_python(value))
        except ValidationError:
            continue  # Not a usable address or number, so leave it blank.
        filled.append(field)
    record_agent_action(
        db,
        workspace_id=enquiry.workspace_id,
        agent_name=agent_name,
        action="enquiry.classified",
        entity_type="enquiry",
        entity_id=enquiry.id,
        data={"category": category, "priority": priority, "filled": filled},
    )
