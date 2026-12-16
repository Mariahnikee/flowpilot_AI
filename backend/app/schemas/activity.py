from datetime import datetime
from typing import Any, Self
from uuid import UUID

from pydantic import Field

from app.models import RunKind, RunStatus, StepStatus
from app.schemas.common import ResponseModel
from app.services.activity import AgentRunRow, RunDetails, RunRow


class RunOut(ResponseModel):
    id: UUID
    enquiry_id: UUID
    enquiry_subject: str = ""
    kind: RunKind
    status: RunStatus
    attempts: int
    error_code: str | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    @classmethod
    def from_row(cls, row: RunRow) -> Self:
        return cls.model_validate(row.run).model_copy(
            update={"enquiry_subject": row.enquiry_subject}
        )


class RunPage(ResponseModel):
    items: list[RunOut]
    total: int


class ToolCallOut(ResponseModel):
    id: UUID
    tool_name: str
    status: StepStatus
    arguments: dict[str, Any]
    result: dict[str, Any] | None
    error_message: str | None
    latency_ms: int | None
    created_at: datetime


class AgentRunOut(ResponseModel):
    id: UUID
    workflow_run_id: UUID
    agent_name: str
    model: str
    status: StepStatus
    output: dict[str, Any] | None
    error_message: str | None
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int | None
    created_at: datetime
    enquiry_id: UUID | None = None
    enquiry_subject: str | None = None
    tool_calls: list[ToolCallOut] = Field(default_factory=list)

    @classmethod
    def from_row(cls, row: AgentRunRow) -> Self:
        return cls.model_validate(row.agent_run).model_copy(
            update={"enquiry_id": row.enquiry_id, "enquiry_subject": row.enquiry_subject}
        )


class AgentRunPage(ResponseModel):
    items: list[AgentRunOut]
    total: int


class RunDetailsOut(RunOut):
    agent_runs: list[AgentRunOut] = Field(default_factory=list)

    @classmethod
    def from_details(cls, details: RunDetails) -> Self:
        agent_runs = [
            AgentRunOut.model_validate(agent_run).model_copy(
                update={"tool_calls": [ToolCallOut.model_validate(call) for call in calls]}
            )
            for agent_run, calls in details.agent_runs
        ]
        return cls.from_row(details).model_copy(update={"agent_runs": agent_runs})


class AgentSummaryOut(ResponseModel):
    agent_name: str
    runs: int
    succeeded: int
    failed: int
    average_latency_ms: int | None
    input_tokens: int
    output_tokens: int
