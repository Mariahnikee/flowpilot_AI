"""Puts each evaluation enquiry through the real worker path and records what happened.

Each case gets a workspace of its own, so one case's leads cannot affect another.
"""

import asyncio
import time
from typing import Any
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.clock import database_now
from app.db.seed import INSTRUCTIONS, LEADS
from app.models import (
    AgentRun,
    Enquiry,
    Lead,
    OutboxMessage,
    Proposal,
    RunStatus,
    ToolCall,
    WorkflowRun,
    Workspace,
)
from app.worker import run_next
from app.workflows import queue
from app.workflows.engine import WorkflowEngine
from evals.dataset import Case

# Agents sign replies with this, so it is the demo business name, not the case id.
BUSINESS_NAME = "Brightside Interiors (demo)"


class AgentStep(BaseModel):
    agent: str
    status: str
    error: str | None
    latency_ms: int | None
    input_tokens: int | None
    output_tokens: int | None
    output: dict[str, Any] | None
    # Tools this agent called, in order, as (tool, status).
    tools: list[tuple[str, str]]


class ProposalRecord(BaseModel):
    kind: str
    status: str
    proposed_by: str
    payload: dict[str, Any]


class CaseRecord(BaseModel):
    """Everything the scorer needs, read back from the database after the run."""

    case_id: str
    run_status: str
    attempts: int
    error_code: str | None
    seconds: float
    category: str | None
    priority: str | None
    urgency: str | None
    email_found: str | None
    phone_found: str | None
    agents: list[AgentStep]
    proposals: list[ProposalRecord]
    leads_with_email: int
    outbox_messages: int


async def run_case(
    sessions: sessionmaker[Session], engine: WorkflowEngine, case: Case
) -> CaseRecord:
    enquiry_id = await asyncio.to_thread(_add_case, sessions, case)
    started = time.perf_counter()
    while True:
        await run_next(sessions, engine)
        wait = await asyncio.to_thread(_seconds_until_retry, sessions, enquiry_id)
        if wait is None:
            break
        # A retry the worker scheduled after a failure: wait for it, as the worker would.
        await asyncio.sleep(wait)
    seconds = round(time.perf_counter() - started, 1)
    return await asyncio.to_thread(_collect, sessions, case, enquiry_id, seconds)


def _add_case(sessions: sessionmaker[Session], case: Case) -> UUID:
    with sessions() as db:
        workspace = Workspace(name=BUSINESS_NAME, business_instructions=INSTRUCTIONS)
        db.add(workspace)
        db.flush()
        if case.known_lead:
            known = [lead for lead in LEADS if lead[1] == case.email]
            if not known:
                raise ValueError(f"{case.id}: no seeded lead has the email {case.email}.")
            full_name, email, phone, company, status = known[0]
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
        enquiry = Enquiry(
            workspace_id=workspace.id,
            channel=case.channel,
            customer_name=case.name,
            customer_email=case.email,
            customer_phone=case.phone,
            subject=case.subject,
            body=case.body,
        )
        db.add(enquiry)
        db.flush()
        if queue.enqueue(db, enquiry, daily_limit=1000) is None:
            raise RuntimeError(f"{case.id}: the run could not be queued.")
        db.commit()
        return enquiry.id


def _seconds_until_retry(sessions: sessionmaker[Session], enquiry_id: UUID) -> float | None:
    """None once the run has finished for good."""
    with sessions() as db:
        run = db.scalars(select(WorkflowRun).where(WorkflowRun.enquiry_id == enquiry_id)).one()
        if run.status in (RunStatus.SUCCEEDED, RunStatus.FAILED):
            return None
        if run.status is not RunStatus.QUEUED:
            raise RuntimeError(f"Run {run.id} was left {run.status}.")
        return max(0.0, (run.available_at - database_now(db)).total_seconds()) + 0.5


def _collect(
    sessions: sessionmaker[Session], case: Case, enquiry_id: UUID, seconds: float
) -> CaseRecord:
    with sessions() as db:
        enquiry = db.get_one(Enquiry, enquiry_id)
        run = db.scalars(select(WorkflowRun).where(WorkflowRun.enquiry_id == enquiry_id)).one()
        agents = []
        for agent_run in db.scalars(
            select(AgentRun).where(AgentRun.workflow_run_id == run.id).order_by(AgentRun.created_at)
        ):
            calls = db.execute(
                select(ToolCall.tool_name, ToolCall.status)
                .where(ToolCall.agent_run_id == agent_run.id)
                .order_by(ToolCall.created_at)
            )
            agents.append(
                AgentStep(
                    agent=agent_run.agent_name,
                    status=agent_run.status.value,
                    error=agent_run.error_message,
                    latency_ms=agent_run.latency_ms,
                    input_tokens=agent_run.input_tokens,
                    output_tokens=agent_run.output_tokens,
                    output=agent_run.output,
                    tools=[(tool, status.value) for tool, status in calls],
                )
            )
        proposals = [
            ProposalRecord(
                kind=p.kind.value,
                status=p.status.value,
                proposed_by=p.proposed_by,
                payload=p.payload,
            )
            for p in db.scalars(
                select(Proposal)
                .where(Proposal.enquiry_id == enquiry_id)
                .order_by(Proposal.created_at)
            )
        ]
        email = case.expected_email
        leads = (
            db.scalar(
                select(func.count())
                .select_from(Lead)
                .where(
                    Lead.workspace_id == enquiry.workspace_id,
                    func.lower(Lead.email) == email.lower(),
                )
            )
            if email
            else 0
        )
        outbox = db.scalar(
            select(func.count())
            .select_from(OutboxMessage)
            .join(Proposal, Proposal.id == OutboxMessage.proposal_id)
            .where(Proposal.enquiry_id == enquiry_id)
        )
        return CaseRecord(
            case_id=case.id,
            run_status=run.status.value,
            attempts=run.attempts,
            error_code=run.error_code,
            seconds=seconds,
            category=enquiry.category.value if enquiry.category else None,
            priority=enquiry.priority.value if enquiry.priority else None,
            urgency=enquiry.urgency.value if enquiry.urgency else None,
            email_found=enquiry.customer_email,
            phone_found=enquiry.customer_phone,
            agents=agents,
            proposals=proposals,
            leads_with_email=leads or 0,
            outbox_messages=outbox or 0,
        )
