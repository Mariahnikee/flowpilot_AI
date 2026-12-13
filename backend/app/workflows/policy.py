"""Which steps an enquiry may and must go through.

The Orchestrator chooses the steps. These rules are the limits on that choice: it cannot
run a step that makes no sense, or finish while a required one is missing.
"""

from dataclasses import dataclass
from enum import StrEnum

from app.models import EnquiryCategory, Level


class Step(StrEnum):
    CLASSIFY = "classify_enquiry"
    LEAD = "manage_lead"
    REPLY = "draft_reply"
    FOLLOW_UP = "plan_follow_up"


LEAD_CATEGORIES = {
    EnquiryCategory.SALES,
    EnquiryCategory.BOOKING,
    EnquiryCategory.PARTNERSHIP,
}


@dataclass(frozen=True)
class Facts:
    category: EnquiryCategory | None  # None until this run has classified the enquiry.
    priority: Level | None
    has_email: bool
    has_phone: bool


def refusal(step: Step, facts: Facts) -> str | None:
    """Why a step may not run now, or None if it may."""
    if step is Step.CLASSIFY:
        return None
    if facts.category is None:
        return "Call classify_enquiry first."
    if facts.category is EnquiryCategory.SPAM:
        return "This enquiry is spam. No further steps are allowed."
    if step is Step.LEAD and not (facts.has_email or facts.has_phone):
        return "There are no contact details, so there is no lead to manage."
    if step is Step.REPLY and not facts.has_email:
        return "There is no email address to reply to. Use plan_follow_up."
    return None


def required_steps(facts: Facts) -> set[Step]:
    steps = {Step.CLASSIFY}
    if facts.category is None or facts.category is EnquiryCategory.SPAM:
        return steps
    if facts.category in LEAD_CATEGORIES and (facts.has_email or facts.has_phone):
        steps.add(Step.LEAD)
    if facts.has_email:
        steps.add(Step.REPLY)
    if not facts.has_email or facts.priority is Level.HIGH:
        steps.add(Step.FOLLOW_UP)
    return steps
