from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.api.deps import AuthDep, Limit, Offset
from app.db.session import SessionDep
from app.models import RunStatus, StepStatus
from app.schemas.activity import (
    AgentRunOut,
    AgentRunPage,
    AgentSummaryOut,
    RunDetailsOut,
    RunOut,
    RunPage,
)
from app.services import activity

router = APIRouter(tags=["activity"])


@router.get("/workflow-runs")
def list_runs(
    auth: AuthDep,
    db: SessionDep,
    status: RunStatus | None = None,
    enquiry_id: UUID | None = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> RunPage:
    rows, total = activity.list_runs(
        db, auth.workspace.id, status=status, enquiry_id=enquiry_id, limit=limit, offset=offset
    )
    return RunPage(items=[RunOut.from_row(row) for row in rows], total=total)


@router.get("/workflow-runs/{run_id}")
def get_run(run_id: UUID, auth: AuthDep, db: SessionDep) -> RunDetailsOut:
    return RunDetailsOut.from_details(activity.get_run(db, auth.workspace.id, run_id))


@router.get("/agent-runs")
def list_agent_runs(
    auth: AuthDep,
    db: SessionDep,
    agent_name: Annotated[str | None, Query(max_length=60)] = None,
    status: StepStatus | None = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> AgentRunPage:
    rows, total = activity.list_agent_runs(
        db, auth.workspace.id, agent_name=agent_name, status=status, limit=limit, offset=offset
    )
    return AgentRunPage(items=[AgentRunOut.from_row(row) for row in rows], total=total)


@router.get("/agent-summary")
def summarise_agents(auth: AuthDep, db: SessionDep) -> list[AgentSummaryOut]:
    return [
        AgentSummaryOut.model_validate(item)
        for item in activity.summarise_agents(db, auth.workspace.id)
    ]
