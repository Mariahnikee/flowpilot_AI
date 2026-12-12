from enum import StrEnum
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.common import (
    CreatedAt,
    Timestamp,
    UpdatedAt,
    UuidPk,
    WorkspaceOwned,
    enum_type,
    same_workspace_fk,
    workspace_key,
)


class LeadStatus(StrEnum):
    NEW = "new"
    CONTACTED = "contacted"
    QUALIFIED = "qualified"
    WON = "won"
    LOST = "lost"


class EnquiryChannel(StrEnum):
    EMAIL = "email"
    WEB_FORM = "web_form"
    PHONE = "phone"
    OTHER = "other"


class EnquiryStatus(StrEnum):
    RECEIVED = "received"
    PROCESSING = "processing"
    AWAITING_APPROVAL = "awaiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"


class EnquiryCategory(StrEnum):
    SALES = "sales"
    SUPPORT = "support"
    BOOKING = "booking"
    BILLING = "billing"
    COMPLAINT = "complaint"
    PARTNERSHIP = "partnership"
    SPAM = "spam"
    OTHER = "other"


class Level(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class TaskStatus(StrEnum):
    OPEN = "open"
    DONE = "done"


class Lead(WorkspaceOwned, Base):
    __tablename__ = "leads"
    __table_args__ = (
        workspace_key(),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        CheckConstraint("email IS NOT NULL OR phone IS NOT NULL", name="contactable"),
        # The last line of defence against duplicates when two workflows run at once.
        # Phone is not unique: people at one company or household share numbers.
        Index(
            "uq_leads_workspace_id_email",
            "workspace_id",
            "email",
            unique=True,
            postgresql_where=text("email IS NOT NULL"),
        ),
        Index("ix_leads_workspace_id_phone", "workspace_id", "phone"),
    )

    id: Mapped[UuidPk]
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(32))
    company: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[LeadStatus] = mapped_column(
        enum_type(LeadStatus, "status"), default=LeadStatus.NEW
    )
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class Enquiry(WorkspaceOwned, Base):
    __tablename__ = "enquiries"
    __table_args__ = (
        workspace_key(),
        same_workspace_fk("lead_id", "leads"),
        Index("ix_enquiries_workspace_id_created_at", "workspace_id", "created_at"),
    )

    id: Mapped[UuidPk]
    lead_id: Mapped[UUID | None] = mapped_column(index=True)
    channel: Mapped[EnquiryChannel] = mapped_column(enum_type(EnquiryChannel, "channel"))
    customer_name: Mapped[str | None] = mapped_column(String(120))
    customer_email: Mapped[str | None] = mapped_column(String(254))
    customer_phone: Mapped[str | None] = mapped_column(String(32))
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[EnquiryStatus] = mapped_column(
        enum_type(EnquiryStatus, "status"), default=EnquiryStatus.RECEIVED
    )
    # Set by the Classification Agent. NULL means "not classified", never a guess.
    category: Mapped[EnquiryCategory | None] = mapped_column(enum_type(EnquiryCategory, "category"))
    intent: Mapped[str | None] = mapped_column(String(300))
    urgency: Mapped[Level | None] = mapped_column(enum_type(Level, "urgency"))
    priority: Mapped[Level | None] = mapped_column(enum_type(Level, "priority"))
    created_by_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class FollowUpTask(WorkspaceOwned, Base):
    __tablename__ = "follow_up_tasks"
    __table_args__ = (
        Index("ix_follow_up_tasks_workspace_id_due_at", "workspace_id", "due_at"),
        same_workspace_fk("proposal_id", "proposals"),
        same_workspace_fk("enquiry_id", "enquiries"),
        same_workspace_fk("lead_id", "leads"),
    )

    id: Mapped[UuidPk]
    # Unique: one approved proposal can create at most one task, however often it is retried.
    proposal_id: Mapped[UUID] = mapped_column(unique=True)
    enquiry_id: Mapped[UUID | None] = mapped_column(index=True)
    lead_id: Mapped[UUID | None] = mapped_column(index=True)
    title: Mapped[str] = mapped_column(String(200))
    notes: Mapped[str] = mapped_column(Text, default="")
    due_at: Mapped[Timestamp]
    status: Mapped[TaskStatus] = mapped_column(
        enum_type(TaskStatus, "status"), default=TaskStatus.OPEN
    )
    created_at: Mapped[CreatedAt]
