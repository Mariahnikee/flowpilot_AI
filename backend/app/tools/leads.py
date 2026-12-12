from typing import Annotated, Any, Literal

from pydantic import Field

from app.models import Lead, LeadStatus, ProposalKind
from app.schemas.common import Name, text_field
from app.schemas.proposal import LeadStatusPayload
from app.services import leads, proposals
from app.tools.runner import AgentTool, NoArgs, ToolArgs, ToolRefusal
from app.tools.scope import ToolScope

Note = Annotated[str, text_field(1000)]
Reason = Annotated[str, text_field(500)]


def _describe(lead: Lead) -> dict[str, Any]:
    return {
        "full_name": lead.full_name,
        "email": lead.email,
        "phone": lead.phone,
        "company": lead.company,
        "status": lead.status,
        "notes": lead.notes,
        "created_at": lead.created_at.isoformat(),
    }


def _linked_lead(scope: ToolScope, *, lock: bool = False) -> Lead:
    lead = leads.get_linked_lead(scope.db, scope.enquiry, lock=lock)
    if lead is None:
        raise ToolRefusal("no_lead", "This enquiry has no lead yet. Use create_lead first.")
    return lead


def _check_duplicates(scope: ToolScope, _: NoArgs) -> dict[str, Any]:
    enquiry = scope.enquiry
    matches = leads.find_matches(scope.db, enquiry)
    return {
        "matches": [
            {
                **_describe(lead),
                "match": "same_person"
                if leads.same_person(lead, enquiry, enquiry.customer_name)
                else "same_phone_only",
            }
            for lead in matches
        ]
    }


class CreateLeadArgs(ToolArgs):
    full_name: Name | None = Field(
        description="The customer's name as written in the enquiry. Null if not stated."
    )
    company: Name | None = Field(description="Their company, only if stated. Otherwise null.")
    notes: Note = Field(description="One or two factual sentences about what they want.")


def _create_lead(scope: ToolScope, args: CreateLeadArgs) -> dict[str, Any]:
    enquiry = scope.enquiry
    if not enquiry.customer_email and not enquiry.customer_phone:
        raise ToolRefusal(
            "no_contact_details", "This enquiry has no email or phone, so no lead can be created."
        )
    # What the customer entered in a form beats what the model read in the text.
    full_name = enquiry.customer_name or args.full_name
    if not full_name:
        raise ToolRefusal("name_unknown", "The customer's name is not known. Do not invent one.")
    lead, created = leads.create_or_link_lead(
        scope.db,
        enquiry,
        full_name=full_name,
        company=args.company,
        notes=args.notes,
        agent_name=scope.agent_name,
    )
    return {"created": created, "lead": _describe(lead)}


def _get_lead(scope: ToolScope, _: NoArgs) -> dict[str, Any]:
    return {"lead": _describe(_linked_lead(scope))}


class UpdateLeadArgs(ToolArgs):
    company: Name | None = Field(description="Saved only if the lead has no company yet.")
    note: Note | None = Field(description="A new fact to add to the lead's notes.")


def _update_lead(scope: ToolScope, args: UpdateLeadArgs) -> dict[str, Any]:
    lead = _linked_lead(scope, lock=True)
    changed = leads.add_lead_details(
        scope.db, lead, company=args.company, note=args.note, agent_name=scope.agent_name
    )
    return {"changed": changed, "lead": _describe(lead)}


class UpdateLeadStatusArgs(ToolArgs):
    status: Literal["contacted", "qualified", "won", "lost"]
    reason: Reason = Field(description="The evidence in the enquiry or history for this change.")


def _update_lead_status(scope: ToolScope, args: UpdateLeadStatusArgs) -> dict[str, Any]:
    lead = _linked_lead(scope, lock=True)
    new_status = LeadStatus(args.status)
    if lead.status == new_status:
        return {"outcome": "unchanged", "status": lead.status}
    if leads.agent_may_change_status(lead.status, new_status):
        leads.change_status_as_agent(
            scope.db, lead, new_status, reason=args.reason, agent_name=scope.agent_name
        )
        return {"outcome": "changed", "status": new_status}

    proposal, created = proposals.propose(
        scope.db,
        scope.enquiry,
        workflow_run_id=scope.workflow_run_id,
        kind=ProposalKind.UPDATE_LEAD_STATUS,
        payload=LeadStatusPayload(lead_id=lead.id, from_status=lead.status, to_status=new_status),
        rationale=args.reason,
        agent_name=scope.agent_name,
    )
    return {
        "outcome": "waiting_for_approval" if created else "already_proposed",
        "proposed_status": proposal.payload["to_status"],
        "status": lead.status,
    }


check_duplicate_leads = AgentTool(
    "check_duplicate_leads",
    "Find existing leads with this enquiry's email or phone number.",
    NoArgs,
    _check_duplicates,
)
create_lead = AgentTool(
    "create_lead",
    "Create a lead for this enquiry's customer. If they already have one, it is linked instead. "
    "Contact details are taken from the enquiry.",
    CreateLeadArgs,
    _create_lead,
)
get_lead = AgentTool("get_lead", "Get the lead linked to this enquiry.", NoArgs, _get_lead)
update_lead = AgentTool(
    "update_lead",
    "Add a company or a note to the linked lead. Existing details are never overwritten.",
    UpdateLeadArgs,
    _update_lead,
)
update_lead_status = AgentTool(
    "update_lead_status",
    "Move the linked lead to a new status. Moving forward to contacted or qualified happens at "
    "once. Any other change is sent to a person for approval.",
    UpdateLeadStatusArgs,
    _update_lead_status,
)
