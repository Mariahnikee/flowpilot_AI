"""Adds a demo workspace: `python -m app.db.seed`. Safe to run more than once.

Enquiries are seeded as received and unclassified. Classifications, drafts and agent
activity only ever come from real agent runs, so none are invented here.
"""

import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import get_engine
from app.models import (
    Enquiry,
    EnquiryChannel,
    Lead,
    LeadStatus,
    Membership,
    Role,
    User,
    Workspace,
)

PEOPLE = [
    ("owner@example.com", "Amara Cole", Role.OWNER),
    ("admin@example.com", "Jonas Reid", Role.ADMIN),
    ("member@example.com", "Priya Nair", Role.MEMBER),
]

INSTRUCTIONS = """\
Brightside Interiors plans and fits kitchens and bathrooms for homes and small offices.
Opening hours: Monday to Friday, 9:00 to 17:30.
Tone: warm, clear and brief. Use the customer's first name.
Offer a free 30-minute design call for new projects.
Never quote a price or promise a date. Say that a colleague will confirm both."""

LEADS = [
    ("Helen Marsh", "helen.marsh@example.com", "+44 20 7946 0101", None, LeadStatus.CONTACTED),
    ("Tom Okafor", "tom@okafor-dental.example.com", None, "Okafor Dental", LeadStatus.QUALIFIED),
]

ENQUIRIES = [
    (
        EnquiryChannel.WEB_FORM,
        "Daniel Frost",
        "daniel.frost@example.com",
        "New kitchen for a small flat",
        "Hi, we have just bought a two-bedroom flat and want to replace the kitchen before "
        "we move in at the end of February. The room is about 3 by 2.5 metres. Could someone "
        "tell me how the design process works and what you would need from us?",
    ),
    (
        EnquiryChannel.EMAIL,
        "Helen Marsh",
        "helen.marsh@example.com",
        "Leak under the sink you fitted",
        "Water is coming from under the new sink and has reached the floorboards. I have "
        "turned the supply off at the stopcock. Please can someone come today?",
    ),
    (
        EnquiryChannel.EMAIL,
        "Tom Okafor",
        "tom@okafor-dental.example.com",
        "Invoice query",
        "Our last invoice lists the worktop twice. Could you check it and send a corrected "
        "copy? We would like to pay it this month.",
    ),
]


def seed(db: Session, password: str) -> bool:
    """Returns False, changing nothing, if the demo workspace already exists."""
    if db.scalar(select(User.id).where(User.email == PEOPLE[0][0])):
        return False

    workspace = Workspace(name="Brightside Interiors (demo)", business_instructions=INSTRUCTIONS)
    db.add(workspace)
    db.flush()
    for email, full_name, role in PEOPLE:
        user = User(email=email, full_name=full_name, password_hash=hash_password(password))
        db.add(user)
        db.flush()
        db.add(Membership(user_id=user.id, workspace_id=workspace.id, role=role))
    for full_name, email, phone, company, status in LEADS:
        db.add(
            Lead(
                workspace_id=workspace.id,
                full_name=full_name,
                email=email,
                phone=phone,
                company=company,
                status=status,
            )
        )
    for channel, name, email, subject, body in ENQUIRIES:
        db.add(
            Enquiry(
                workspace_id=workspace.id,
                channel=channel,
                customer_name=name,
                customer_email=email,
                subject=subject,
                body=body,
            )
        )
    db.commit()
    return True


def main() -> None:
    settings = get_settings()
    if settings.app_env == "production":
        sys.exit("Refusing to add demo accounts to a production database.")
    if settings.seed_user_password is None:
        sys.exit("Set SEED_USER_PASSWORD first. See .env.example.")
    with Session(get_engine()) as db:
        added = seed(db, settings.seed_user_password.get_secret_value())
    print("Demo workspace added." if added else "Demo workspace already exists.")


if __name__ == "__main__":
    main()
