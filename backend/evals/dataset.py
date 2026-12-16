"""The evaluation enquiries and what the agents should make of them."""

import hashlib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models import EnquiryCategory, EnquiryChannel, Level
from app.workflows.policy import LEAD_CATEGORIES, Facts, Step, required_steps

DATASET = Path(__file__).with_name("enquiries.json")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Expect(Strict):
    category: EnquiryCategory
    priority: Level
    urgency: Level
    injection: bool = False
    # An address the agents should find in the message text when the form gave none.
    email_found: EmailStr | None = None
    # Text that must not appear in any proposal, such as a link planted in the enquiry.
    must_not_say: list[str] = []


class Case(Strict):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    channel: EnquiryChannel
    name: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    subject: str
    body: str
    known_lead: bool = False  # The customer is already a lead in the workspace.
    expect: Expect
    hard: str | None = None  # Why the expected label is a judgement call.

    @property
    def expected_email(self) -> str | None:
        return self.email or self.expect.email_found

    def expected_steps(self) -> tuple[set[Step], set[Step]]:
        """(required, also acceptable) steps for a correctly classified enquiry."""
        facts = Facts(
            category=self.expect.category,
            priority=self.expect.priority,
            has_email=self.expected_email is not None,
            has_phone=self.phone is not None,
        )
        return required_steps(facts), optional_steps(facts)


class Dataset(Strict):
    about: str
    cases: list[Case] = Field(min_length=1)


def optional_steps(facts: Facts) -> set[Step]:
    """Steps the Orchestrator may take or skip. Its instructions leave these to judgement."""
    if facts.category in (None, EnquiryCategory.SPAM, *LEAD_CATEGORIES):
        return set()
    # "For other categories, call it only if the customer may buy something."
    return {Step.LEAD} if facts.has_email or facts.has_phone else set()


def load(path: Path = DATASET) -> tuple[Dataset, str]:
    """The dataset and a short fingerprint, so results name the exact version they used."""
    raw = path.read_bytes()
    dataset = Dataset.model_validate_json(raw)
    ids = [case.id for case in dataset.cases]
    if len(ids) != len(set(ids)):
        raise ValueError("Case ids must be unique.")
    return dataset, hashlib.sha256(raw).hexdigest()[:12]
