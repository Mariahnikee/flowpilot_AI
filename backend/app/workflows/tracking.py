"""Records each agent run: what it returned, how long it took and what it used."""

from typing import Any
from uuid import UUID

from agents import Usage
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AgentRun, StepStatus
from app.tools.scope import RunContext


def start_agent_run(context: RunContext, agent_name: str, model: str) -> UUID:
    with context.sessions() as db:
        agent_run = AgentRun(
            workspace_id=context.workspace_id,
            workflow_run_id=context.workflow_run_id,
            agent_name=agent_name,
            model=model,
        )
        db.add(agent_run)
        db.commit()
        context.agent_run_ids[agent_name] = agent_run.id
        return agent_run.id


def finish_agent_run(
    context: RunContext,
    agent_run_id: UUID,
    status: StepStatus,
    *,
    latency_ms: int,
    usage: Usage | None,
    output: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    with context.sessions() as db:
        agent_run = db.get_one(AgentRun, agent_run_id)
        agent_run.status = status
        agent_run.output = output
        agent_run.error_message = error
        agent_run.latency_ms = latency_ms
        if usage is not None:
            agent_run.input_tokens = usage.input_tokens
            agent_run.output_tokens = usage.output_tokens
        db.commit()


def successful_outputs(db: Session, workflow_run_id: UUID) -> dict[str, dict[str, Any]]:
    """Finished work by agent name. A retried run reuses it instead of paying twice."""
    rows = db.execute(
        select(AgentRun.agent_name, AgentRun.output)
        .where(
            AgentRun.workflow_run_id == workflow_run_id,
            AgentRun.status == StepStatus.SUCCEEDED,
        )
        .order_by(AgentRun.created_at)
    )
    return {name: output or {} for name, output in rows}
