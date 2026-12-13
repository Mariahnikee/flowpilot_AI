from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.common import (
    CreatedAt,
    Timestamp,
    UuidPk,
    WorkspaceOwned,
    enum_type,
    same_workspace_fk,
    workspace_key,
)


class RunKind(StrEnum):
    ENQUIRY = "enquiry"  # Process a new enquiry.
    FOLLOW_UP = "follow_up"  # Look again at an enquiry that is overdue for a reply.


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class StepStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    BLOCKED = "blocked"  # Stopped by a guardrail.


class WorkflowRun(WorkspaceOwned, Base):
    """One attempt to process an enquiry. Also the job queue the worker reads from."""

    __tablename__ = "workflow_runs"
    __table_args__ = (
        workspace_key(),
        same_workspace_fk("enquiry_id", "enquiries"),
        Index(
            "uq_workflow_runs_active_enquiry",
            "enquiry_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
        Index("ix_workflow_runs_status_available_at", "status", "available_at"),
    )

    id: Mapped[UuidPk]
    enquiry_id: Mapped[UUID] = mapped_column(index=True)
    kind: Mapped[RunKind] = mapped_column(enum_type(RunKind, "kind"), default=RunKind.ENQUIRY)
    status: Mapped[RunStatus] = mapped_column(
        enum_type(RunStatus, "status"), default=RunStatus.QUEUED
    )
    attempts: Mapped[int] = mapped_column(default=0)
    available_at: Mapped[CreatedAt]  # Moved into the future to delay a retry.
    locked_until: Mapped[Timestamp | None]  # After this, a crashed worker's run is reclaimed.
    error_code: Mapped[str | None] = mapped_column(String(60))
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]
    started_at: Mapped[Timestamp | None]
    finished_at: Mapped[Timestamp | None]


class AgentRun(WorkspaceOwned, Base):
    __tablename__ = "agent_runs"
    __table_args__ = (workspace_key(), same_workspace_fk("workflow_run_id", "workflow_runs"))

    id: Mapped[UuidPk]
    workflow_run_id: Mapped[UUID] = mapped_column(index=True)
    agent_name: Mapped[str] = mapped_column(String(60))
    model: Mapped[str] = mapped_column(String(80))
    status: Mapped[StepStatus] = mapped_column(
        enum_type(StepStatus, "status"), default=StepStatus.RUNNING
    )
    output: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_message: Mapped[str | None] = mapped_column(Text)
    # NULL means "not measured", which is different from zero.
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    latency_ms: Mapped[int | None]
    created_at: Mapped[CreatedAt]


class ToolCall(WorkspaceOwned, Base):
    __tablename__ = "tool_calls"
    __table_args__ = (same_workspace_fk("agent_run_id", "agent_runs"),)

    id: Mapped[UuidPk]
    agent_run_id: Mapped[UUID] = mapped_column(index=True)
    tool_name: Mapped[str] = mapped_column(String(80))
    arguments: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    status: Mapped[StepStatus] = mapped_column(
        enum_type(StepStatus, "status"), default=StepStatus.RUNNING
    )
    error_message: Mapped[str | None] = mapped_column(Text)
    latency_ms: Mapped[int | None]
    created_at: Mapped[CreatedAt]
