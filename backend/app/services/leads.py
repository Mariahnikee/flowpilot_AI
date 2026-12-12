from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.contact import normalise_phone
from app.models import Enquiry, Lead, LeadStatus
from app.services.audit import record_agent_action

# The progress an agent may record itself. Everything else, including won, lost,
# reopening and moving backwards, needs a person.
_AGENT_ALLOWED = {
    (LeadStatus.NEW, LeadStatus.CONTACTED),
    (LeadStatus.NEW, LeadStatus.QUALIFIED),
    (LeadStatus.CONTACTED, LeadStatus.QUALIFIED),
}


def agent_may_change_status(current: LeadStatus, new: LeadStatus) -> bool:
    return (current, new) in _AGENT_ALLOWED


def find_matches(db: Session, enquiry: Enquiry) -> list[Lead]:
    """Leads in this workspace that share the enquiry's email or phone, best match first."""
    phone = normalise_phone(enquiry.customer_phone) if enquiry.customer_phone else None
    conditions = []
    if enquiry.customer_email:
        conditions.append(Lead.email == enquiry.customer_email)
    if phone:
        conditions.append(Lead.phone == phone)
    if not conditions:
        return []
    matches = db.scalars(
        select(Lead)
        .where(Lead.workspace_id == enquiry.workspace_id, or_(*conditions))
        .order_by(Lead.created_at)
        .limit(10)
    )
    return sorted(matches, key=lambda lead: not _same_email(lead, enquiry))


def same_person(lead: Lead, enquiry: Enquiry, full_name: str | None) -> bool:
    """Same email, or same phone and name. Same phone alone may be a colleague or relative."""
    if _same_email(lead, enquiry):
        return True
    return bool(full_name) and lead.full_name.casefold() == (full_name or "").casefold()


def create_or_link_lead(
    db: Session,
    enquiry: Enquiry,
    *,
    full_name: str,
    company: str | None,
    notes: str,
    agent_name: str,
) -> tuple[Lead, bool]:
    """Returns (lead, created). An existing lead for the same person is linked instead."""
    if (linked := get_linked_lead(db, enquiry)) is not None:
        return linked, False

    existing = next(
        (lead for lead in find_matches(db, enquiry) if same_person(lead, enquiry, full_name)), None
    )
    created = False
    if existing is None:
        lead = Lead(
            workspace_id=enquiry.workspace_id,
            full_name=full_name,
            email=enquiry.customer_email,
            phone=normalise_phone(enquiry.customer_phone) if enquiry.customer_phone else None,
            company=company,
            notes=notes,
        )
        try:
            with db.begin_nested():
                db.add(lead)
        except IntegrityError:
            # Another workflow created this lead a moment ago. The unique index caught it.
            existing = db.scalars(
                select(Lead).where(
                    Lead.workspace_id == enquiry.workspace_id, Lead.email == enquiry.customer_email
                )
            ).one()
        else:
            existing, created = lead, True

    enquiry.lead_id = existing.id
    record_agent_action(
        db,
        workspace_id=enquiry.workspace_id,
        agent_name=agent_name,
        action="lead.created" if created else "lead.linked",
        entity_type="lead",
        entity_id=existing.id,
        data={"enquiry_id": str(enquiry.id)},
    )
    return existing, created


def get_linked_lead(db: Session, enquiry: Enquiry, *, lock: bool = False) -> Lead | None:
    if enquiry.lead_id is None:
        return None
    query = select(Lead).where(
        Lead.id == enquiry.lead_id, Lead.workspace_id == enquiry.workspace_id
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    return db.scalar(query)


def add_lead_details(
    db: Session, lead: Lead, *, company: str | None, note: str | None, agent_name: str
) -> list[str]:
    """Only fills gaps and appends, so an agent cannot overwrite what a person entered."""
    changed = []
    if company and not lead.company:
        lead.company = company
        changed.append("company")
    if note and note not in lead.notes:
        lead.notes = f"{lead.notes}\n\n{note}".strip()
        changed.append("notes")
    if changed:
        record_agent_action(
            db,
            workspace_id=lead.workspace_id,
            agent_name=agent_name,
            action="lead.updated",
            entity_type="lead",
            entity_id=lead.id,
            data={"fields": changed},
        )
    return changed


def change_status_as_agent(
    db: Session, lead: Lead, new_status: LeadStatus, *, reason: str, agent_name: str
) -> None:
    if not agent_may_change_status(lead.status, new_status):
        raise PermissionError(f"An agent may not change {lead.status} to {new_status}")
    record_agent_action(
        db,
        workspace_id=lead.workspace_id,
        agent_name=agent_name,
        action="lead.status_changed",
        entity_type="lead",
        entity_id=lead.id,
        data={"from": lead.status, "to": new_status, "reason": reason},
    )
    lead.status = new_status


def _same_email(lead: Lead, enquiry: Enquiry) -> bool:
    return enquiry.customer_email is not None and lead.email == enquiry.customer_email
