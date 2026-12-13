"""Checks on an agent's final answer. A failed check makes the specialist try again."""

import asyncio
from typing import Any

from agents import (
    Agent,
    GuardrailFunctionOutput,
    OutputGuardrail,
    RunContextWrapper,
)
from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.agents.outputs import Classification, FollowUpResult, LeadResult
from app.core.contact import normalise_phone
from app.models import Enquiry, Proposal, ProposalKind
from app.tools.scope import RunContext


def ungrounded_details(result: Classification, enquiry: Enquiry) -> list[str]:
    """Extracted contact details that do not appear in the enquiry, so were made up."""
    source = " ".join(
        filter(
            None,
            [
                enquiry.subject,
                enquiry.body,
                enquiry.customer_name,
                enquiry.customer_email,
                enquiry.customer_phone,
            ],
        )
    ).casefold()
    problems = []
    if result.customer_name and any(
        part not in source for part in result.customer_name.casefold().split()
    ):
        problems.append("customer_name")
    if result.customer_email and result.customer_email.casefold() not in source:
        problems.append("customer_email")
    if result.customer_phone:
        digits = normalise_phone(result.customer_phone).lstrip("+")
        if not digits or digits not in "".join(char for char in source if char.isdigit()):
            problems.append("customer_phone")
    return problems


def _proposal_exists(db: Session, enquiry: Enquiry, *kinds: ProposalKind) -> bool:
    return bool(
        db.scalar(
            select(exists().where(Proposal.enquiry_id == enquiry.id, Proposal.kind.in_(kinds)))
        )
    )


def _check_classification(_: Session, enquiry: Enquiry, output: Any) -> str | None:
    assert isinstance(output, Classification)  # noqa: S101
    problems = ungrounded_details(output, enquiry)
    return f"not in the enquiry: {', '.join(problems)}" if problems else None


def _check_lead(_: Session, enquiry: Enquiry, output: Any) -> str | None:
    assert isinstance(output, LeadResult)  # noqa: S101
    claimed = output.outcome == "saved"
    return "claims a lead was saved, but none was" if claimed and not enquiry.lead_id else None


def _check_response(db: Session, enquiry: Enquiry, _: Any) -> str | None:
    if _proposal_exists(db, enquiry, ProposalKind.SEND_REPLY):
        return None
    return "finished without proposing a reply"


def _check_follow_up(db: Session, enquiry: Enquiry, output: Any) -> str | None:
    assert isinstance(output, FollowUpResult)  # noqa: S101
    kinds = (ProposalKind.CREATE_FOLLOW_UP_TASK, ProposalKind.SEND_FOLLOW_UP)
    if _proposal_exists(db, enquiry, *kinds):
        return None
    if output.outcome == "proposed":
        return "claims a follow-up was proposed, but none was"
    if not enquiry.customer_email:
        return "nobody can reply by email, so a follow-up is needed"
    return None


def _guardrail(check: Any, name: str) -> OutputGuardrail[RunContext]:
    async def run(
        ctx: RunContextWrapper[RunContext], _: Agent[Any], output: Any
    ) -> GuardrailFunctionOutput:
        def in_session() -> str | None:
            with ctx.context.sessions() as db:
                problem: str | None = check(db, db.get_one(Enquiry, ctx.context.enquiry_id), output)
                return problem

        problem = await asyncio.to_thread(in_session)
        return GuardrailFunctionOutput(output_info=problem, tripwire_triggered=problem is not None)

    return OutputGuardrail(guardrail_function=run, name=name)


details_are_grounded = _guardrail(_check_classification, "details_are_grounded")
lead_was_saved = _guardrail(_check_lead, "lead_was_saved")
reply_was_proposed = _guardrail(_check_response, "reply_was_proposed")
follow_up_was_proposed = _guardrail(_check_follow_up, "follow_up_was_proposed")
