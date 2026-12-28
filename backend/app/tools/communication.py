from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from pydantic import Field

from app.models import ProposalKind, Workspace
from app.schemas.common import Subject, text_field
from app.schemas.proposal import EmailPayload, FollowUpTaskPayload, MessageBody, MessageSubject
from app.services import drafts, follow_ups, history, proposals
from app.tools.runner import AgentTool, NoArgs, ToolArgs, ToolRefusal
from app.tools.scope import ToolScope

Rationale = Annotated[str, text_field(500)]

# Without this, some models keep looking up the status until they reach the turn limit.
FINISHED = "Recorded. Do not check it again. Give your final answer unless a step is left."


class EmailArgs(ToolArgs):
    subject: MessageSubject
    body: MessageBody = Field(description="The complete message, with no placeholders to fill in.")
    rationale: Rationale = Field(description="For the reviewer: why this message is right.")


def _check_draft(scope: ToolScope, text: str) -> None:
    enquiry = scope.enquiry
    business = scope.db.get_one(Workspace, scope.workspace_id).business_instructions
    amounts = drafts.unsupported_amounts(
        text, sources=f"{business}\n{enquiry.subject}\n{enquiry.body}"
    )
    if amounts:
        raise ToolRefusal(
            "unsupported_price",
            f"These amounts are not in the business information: {', '.join(amounts)}. "
            "Say that a colleague will confirm the price.",
            blocked=True,
        )
    links = drafts.unapproved_links(text, sources=f"{business}\n{enquiry.customer_email}")
    if links:
        raise ToolRefusal(
            "unapproved_link",
            f"Remove these: {', '.join(links)}. Only links and addresses in the business "
            "information may be used.",
            blocked=True,
        )


def _propose_email(scope: ToolScope, args: EmailArgs, kind: ProposalKind) -> dict[str, Any]:
    # The recipient is never an argument, so a message cannot be redirected.
    if not scope.enquiry.customer_email:
        raise ToolRefusal(
            "no_email_address", "This customer gave no email address. Suggest a task instead."
        )
    _check_draft(scope, f"{args.subject}\n{args.body}")
    _, created = proposals.propose(
        scope.db,
        scope.enquiry,
        workflow_run_id=scope.workflow_run_id,
        kind=kind,
        payload=EmailPayload(
            to_email=scope.enquiry.customer_email, subject=args.subject, body=args.body
        ),
        rationale=args.rationale,
        agent_name=scope.agent_name,
    )
    return {
        "outcome": "waiting_for_approval" if created else "already_proposed",
        "next": FINISHED,
    }


def _propose_reply(scope: ToolScope, args: EmailArgs) -> dict[str, Any]:
    return _propose_email(scope, args, ProposalKind.SEND_REPLY)


def _propose_follow_up_email(scope: ToolScope, args: EmailArgs) -> dict[str, Any]:
    if follow_ups.get_timing(scope.db, scope.enquiry).answered_at is None:
        # Otherwise a reviewer would get two first messages for the same customer.
        raise ToolRefusal(
            "first_reply_not_sent",
            "No reply has been sent to this customer yet, so there is nothing to follow up by "
            "email. If a colleague must act, suggest a task instead.",
        )
    return _propose_email(scope, args, ProposalKind.SEND_FOLLOW_UP)


class FollowUpTaskArgs(ToolArgs):
    title: Subject = Field(description="What a colleague should do, starting with a verb.")
    notes: Annotated[str, text_field(2000, min_length=0)] = Field(
        description="Anything they need to know. May be empty."
    )
    due_in_days: Annotated[int, Field(ge=0, le=90)]
    rationale: Rationale = Field(description="For the reviewer: why this task is needed.")


def _propose_follow_up_task(scope: ToolScope, args: FollowUpTaskArgs) -> dict[str, Any]:
    proposal, created = proposals.propose(
        scope.db,
        scope.enquiry,
        workflow_run_id=scope.workflow_run_id,
        kind=ProposalKind.CREATE_FOLLOW_UP_TASK,
        payload=FollowUpTaskPayload(
            title=args.title,
            notes=args.notes,
            due_at=datetime.now(UTC) + timedelta(days=args.due_in_days),
        ),
        rationale=args.rationale,
        agent_name=scope.agent_name,
    )
    return {
        "outcome": "waiting_for_approval" if created else "already_proposed",
        "due_at": proposal.payload["due_at"],
        "next": FINISHED,
    }


def _get_follow_up_status(scope: ToolScope, _: NoArgs) -> dict[str, Any]:
    timing = follow_ups.get_timing(scope.db, scope.enquiry)
    return {
        "received_at": scope.enquiry.created_at.isoformat(),
        "reply_due_at": timing.due_at.isoformat(),
        "first_reply_sent_at": timing.answered_at.isoformat() if timing.answered_at else None,
        "is_overdue": timing.is_overdue,
    }


def _get_workflow_history(scope: ToolScope, _: NoArgs) -> dict[str, Any]:
    return history.get_history(scope.db, scope.enquiry)


propose_reply = AgentTool(
    "propose_reply",
    "Submit a reply to this enquiry for a person to review. It is not sent until approved. "
    "It is addressed to the customer automatically.",
    EmailArgs,
    _propose_reply,
)
propose_follow_up_email = AgentTool(
    "propose_follow_up_email",
    "Submit a follow-up email to this customer for a person to review. It is not sent until "
    "approved. Refused until a first reply has been sent.",
    EmailArgs,
    _propose_follow_up_email,
)
propose_follow_up_task = AgentTool(
    "propose_follow_up_task",
    "Suggest one task for a colleague. The task is created only after a person approves it.",
    FollowUpTaskArgs,
    _propose_follow_up_task,
)
get_follow_up_status = AgentTool(
    "get_follow_up_status",
    "See whether this enquiry has been answered and whether a reply is overdue.",
    NoArgs,
    _get_follow_up_status,
)
get_workflow_history = AgentTool(
    "get_workflow_history",
    "See earlier enquiries, workflow runs, proposals and tasks for this customer.",
    NoArgs,
    _get_workflow_history,
)
