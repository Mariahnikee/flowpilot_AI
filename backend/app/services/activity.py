"""What the agents did: workflow runs, the agent runs inside them, and their tool calls."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.pages import fetch_page
from app.models import AgentRun, Enquiry, RunStatus, StepStatus, ToolCall, WorkflowRun


@dataclass(frozen=True)
class RunRow:
    run: WorkflowRun
    enquiry_subject: str


@dataclass(frozen=True)
class RunDetails(RunRow):
    agent_runs: list[tuple[AgentRun, list[ToolCall]]]


@dataclass(frozen=True)
class AgentRunRow:
    agent_run: AgentRun
    enquiry_id: UUID
    enquiry_subject: str


@dataclass(frozen=True)
class AgentSummary:
    agent_name: str
    runs: int
    succeeded: int
    failed: int
    average_latency_ms: int | None
    input_tokens: int
    output_tokens: int


def list_runs(
    db: Session,
    workspace_id: UUID,
    *,
    status: RunStatus | None,
    enquiry_id: UUID | None,
    limit: int,
    offset: int,
) -> tuple[list[RunRow], int]:
    query = (
        select(WorkflowRun, Enquiry.subject)
        .join(Enquiry, Enquiry.id == WorkflowRun.enquiry_id)
        .where(WorkflowRun.workspace_id == workspace_id)
    )
    if status is not None:
        query = query.where(WorkflowRun.status == status)
    if enquiry_id is not None:
        query = query.where(WorkflowRun.enquiry_id == enquiry_id)
    rows, total = fetch_page(
        db, query, WorkflowRun.created_at.desc(), WorkflowRun.id, limit=limit, offset=offset
    )
    return [RunRow(run, subject) for run, subject in rows], total


def get_run(db: Session, workspace_id: UUID, run_id: UUID) -> RunDetails:
    row = db.execute(
        select(WorkflowRun, Enquiry.subject)
        .join(Enquiry, Enquiry.id == WorkflowRun.enquiry_id)
        .where(WorkflowRun.id == run_id, WorkflowRun.workspace_id == workspace_id)
    ).one_or_none()
    if row is None:
        raise AppError(404, "run_not_found", "This workflow run does not exist.")
    agent_runs = list(
        db.scalars(
            select(AgentRun).where(AgentRun.workflow_run_id == run_id).order_by(AgentRun.created_at)
        )
    )
    calls: dict[UUID, list[ToolCall]] = {agent_run.id: [] for agent_run in agent_runs}
    for call in db.scalars(
        select(ToolCall).where(ToolCall.agent_run_id.in_(calls)).order_by(ToolCall.created_at)
    ):
        calls[call.agent_run_id].append(call)
    run, subject = row
    return RunDetails(run, subject, [(item, calls[item.id]) for item in agent_runs])


def list_agent_runs(
    db: Session,
    workspace_id: UUID,
    *,
    agent_name: str | None,
    status: StepStatus | None,
    limit: int,
    offset: int,
) -> tuple[list[AgentRunRow], int]:
    query = (
        select(AgentRun, Enquiry.id.label("enquiry_id"), Enquiry.subject)
        .join(WorkflowRun, WorkflowRun.id == AgentRun.workflow_run_id)
        .join(Enquiry, Enquiry.id == WorkflowRun.enquiry_id)
        .where(AgentRun.workspace_id == workspace_id)
    )
    if agent_name is not None:
        query = query.where(AgentRun.agent_name == agent_name)
    if status is not None:
        query = query.where(AgentRun.status == status)
    rows, total = fetch_page(
        db, query, AgentRun.created_at.desc(), AgentRun.id, limit=limit, offset=offset
    )
    return [AgentRunRow(run, enquiry_id, subject) for run, enquiry_id, subject in rows], total


def summarise_agents(db: Session, workspace_id: UUID) -> list[AgentSummary]:
    rows = db.execute(
        select(
            AgentRun.agent_name,
            func.count(),
            func.count().filter(AgentRun.status == StepStatus.SUCCEEDED),
            func.count().filter(AgentRun.status == StepStatus.FAILED),
            cast(func.avg(AgentRun.latency_ms), Integer),
            func.coalesce(func.sum(AgentRun.input_tokens), 0),
            func.coalesce(func.sum(AgentRun.output_tokens), 0),
        )
        .where(AgentRun.workspace_id == workspace_id)
        .group_by(AgentRun.agent_name)
        .order_by(AgentRun.agent_name)
    )
    return [
        AgentSummary(name, runs, succeeded, failed, latency, tokens_in, tokens_out)
        for name, runs, succeeded, failed, latency, tokens_in, tokens_out in rows
    ]
