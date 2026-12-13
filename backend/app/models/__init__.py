"""Importing this package registers every table with `Base.metadata`."""

from app.db.base import Base
from app.models.approval import (
    ActorType,
    AuditEvent,
    MessageStatus,
    OutboxMessage,
    Proposal,
    ProposalKind,
    ProposalStatus,
)
from app.models.crm import (
    Enquiry,
    EnquiryCategory,
    EnquiryChannel,
    EnquiryStatus,
    FollowUpTask,
    Lead,
    LeadStatus,
    Level,
    TaskStatus,
)
from app.models.identity import AuthSession, LoginFailure, Membership, Role, User, Workspace
from app.models.workflow import AgentRun, RunKind, RunStatus, StepStatus, ToolCall, WorkflowRun

__all__ = [
    "ActorType",
    "AgentRun",
    "AuditEvent",
    "AuthSession",
    "Base",
    "Enquiry",
    "EnquiryCategory",
    "EnquiryChannel",
    "EnquiryStatus",
    "FollowUpTask",
    "Lead",
    "LeadStatus",
    "Level",
    "LoginFailure",
    "Membership",
    "MessageStatus",
    "OutboxMessage",
    "Proposal",
    "ProposalKind",
    "ProposalStatus",
    "Role",
    "RunKind",
    "RunStatus",
    "StepStatus",
    "TaskStatus",
    "ToolCall",
    "User",
    "WorkflowRun",
    "Workspace",
]
