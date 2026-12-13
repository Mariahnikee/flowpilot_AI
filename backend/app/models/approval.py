from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint, text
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


class ProposalKind(StrEnum):
    SEND_REPLY = "send_reply"
    SEND_FOLLOW_UP = "send_follow_up"
    CREATE_FOLLOW_UP_TASK = "create_follow_up_task"
    UPDATE_LEAD_STATUS = "update_lead_status"


class ProposalStatus(StrEnum):
    PENDING = "pending"
    REJECTED = "rejected"
    APPROVED = "approved"
    EXECUTED = "executed"
    FAILED = "failed"


class MessageStatus(StrEnum):
    QUEUED = "queued"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"
    UNKNOWN = "unknown"  # May have been sent. A person must check; never resent automatically.


class ActorType(StrEnum):
    USER = "user"
    AGENT = "agent"
    SYSTEM = "system"


class Proposal(WorkspaceOwned, Base):
    """An action an agent wants to take. Nothing happens until a person approves it."""

    __tablename__ = "proposals"
    __table_args__ = (
        workspace_key(),
        UniqueConstraint("workspace_id", "dedupe_key"),
        same_workspace_fk("workflow_run_id", "workflow_runs"),
        same_workspace_fk("enquiry_id", "enquiries"),
        same_workspace_fk("lead_id", "leads"),
        # The database itself refuses a decision that does not say who made it and when.
        CheckConstraint(
            "(status = 'pending') = (decided_by_id IS NULL)"
            " AND (decided_by_id IS NULL) = (decided_at IS NULL)",
            name="decision_recorded",
        ),
        Index("ix_proposals_workspace_id_status", "workspace_id", "status"),
        # A reviewer never sees two competing drafts of the same thing for one enquiry.
        Index(
            "uq_proposals_pending_enquiry_kind",
            "enquiry_id",
            "kind",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[UuidPk]
    workflow_run_id: Mapped[UUID | None] = mapped_column(index=True)
    enquiry_id: Mapped[UUID | None] = mapped_column(index=True)
    lead_id: Mapped[UUID | None] = mapped_column(index=True)
    kind: Mapped[ProposalKind] = mapped_column(enum_type(ProposalKind, "kind"))
    proposed_by: Mapped[str] = mapped_column(String(60))
    rationale: Mapped[str] = mapped_column(Text, default="")
    # `payload` is what runs. `original_payload` keeps the agent's version after edits.
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    original_payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # Stops a retried agent from proposing the same action twice.
    dedupe_key: Mapped[str] = mapped_column(String(120))
    status: Mapped[ProposalStatus] = mapped_column(
        enum_type(ProposalStatus, "status"), default=ProposalStatus.PENDING
    )
    # Increases on every edit, so nobody approves text that changed while they read it.
    version: Mapped[int] = mapped_column(default=1)
    decided_by_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[Timestamp | None]
    decision_note: Mapped[str | None] = mapped_column(Text)
    executed_at: Mapped[Timestamp | None]
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]


class OutboxMessage(WorkspaceOwned, Base):
    """An approved email. Written in the same transaction as the approval."""

    __tablename__ = "outbox_messages"
    __table_args__ = (
        same_workspace_fk("proposal_id", "proposals"),
        Index("ix_outbox_messages_status_available_at", "status", "available_at"),
    )

    id: Mapped[UuidPk]
    proposal_id: Mapped[UUID] = mapped_column(unique=True)
    to_email: Mapped[str] = mapped_column(String(254))
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[MessageStatus] = mapped_column(
        enum_type(MessageStatus, "status"), default=MessageStatus.QUEUED
    )
    attempts: Mapped[int] = mapped_column(default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]
    # Not tried before this time. Moved forward after a failed attempt.
    available_at: Mapped[CreatedAt]
    locked_until: Mapped[Timestamp | None]
    sent_at: Mapped[Timestamp | None]
    # The sender that accepted it: "smtp", or "file" for local development.
    delivered_via: Mapped[str | None] = mapped_column(String(40))


class AuditEvent(WorkspaceOwned, Base):
    """Append-only: a trigger created in the first migration blocks UPDATE and DELETE."""

    __tablename__ = "audit_events"
    __table_args__ = (
        CheckConstraint(
            "(actor_type = 'user') = (actor_user_id IS NOT NULL)", name="user_actor_identified"
        ),
        Index("ix_audit_events_workspace_id_created_at", "workspace_id", "created_at"),
        Index("ix_audit_events_entity", "entity_type", "entity_id"),
    )

    id: Mapped[UuidPk]
    actor_type: Mapped[ActorType] = mapped_column(enum_type(ActorType, "actor_type"))
    actor_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    actor_name: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(60))
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[UUID]
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[CreatedAt]
