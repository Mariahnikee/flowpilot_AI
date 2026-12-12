from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy.orm import Session, sessionmaker

from app.models import Enquiry


@dataclass
class RunContext:
    """Passed to the Agents SDK as the run's context. The model never sees it.

    It fixes the workspace and enquiry for the whole run, so no prompt can change them.
    """

    sessions: sessionmaker[Session]
    workspace_id: UUID
    enquiry_id: UUID
    workflow_run_id: UUID
    # Agent name -> its current agent_runs row. Every tool call is logged against one.
    agent_run_ids: dict[str, UUID] = field(default_factory=dict)


@dataclass(frozen=True)
class ToolScope:
    """What one tool call may work with: this enquiry, and records reached through it."""

    db: Session
    enquiry: Enquiry
    workflow_run_id: UUID
    agent_name: str

    @property
    def workspace_id(self) -> UUID:
        return self.enquiry.workspace_id
