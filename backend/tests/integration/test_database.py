from datetime import UTC, datetime
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, delete, inspect, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    ActorType,
    AuditEvent,
    Enquiry,
    EnquiryChannel,
    Lead,
    Proposal,
    ProposalKind,
    ProposalStatus,
    WorkflowRun,
    Workspace,
)
from tests.integration.conftest import NewClient

pytestmark = pytest.mark.integration


@pytest.fixture
def workspace(db: Session) -> Workspace:
    item = Workspace(name="One")
    db.add(item)
    db.flush()
    return item


def add_enquiry(db: Session, workspace: Workspace, **values: object) -> Enquiry:
    item = Enquiry(
        workspace_id=workspace.id,
        channel=EnquiryChannel.EMAIL,
        subject="Hello",
        body="Hi",
        **values,
    )
    db.add(item)
    db.flush()
    return item


def test_ready_when_the_database_is_up(new_client: NewClient) -> None:
    response = new_client().get("/api/health/ready")
    assert response.json() == {"status": "ok", "database": "ok"}


def test_migrations_go_down_and_up_and_match_the_models(
    alembic_config: Config, engine: Engine
) -> None:
    command.downgrade(alembic_config, "base")
    assert inspect(engine).get_table_names() == ["alembic_version"]
    command.upgrade(alembic_config, "head")
    command.check(alembic_config)  # Raises if a model change has no migration.


def test_lead_email_is_unique_within_a_workspace_only(db: Session, workspace: Workspace) -> None:
    other = Workspace(name="Two")
    db.add(other)
    db.flush()
    db.add(Lead(workspace_id=workspace.id, full_name="A", email="a@example.com"))
    db.add(Lead(workspace_id=other.id, full_name="A", email="a@example.com"))
    db.flush()
    db.add(Lead(workspace_id=workspace.id, full_name="Copy", email="a@example.com"))
    with pytest.raises(IntegrityError, match="uq_leads_workspace_id_email"):
        db.flush()


def test_enquiry_cannot_point_at_another_workspaces_lead(db: Session, workspace: Workspace) -> None:
    other = Workspace(name="Two")
    db.add(other)
    db.flush()
    lead = Lead(workspace_id=other.id, full_name="Theirs", email="theirs@example.com")
    db.add(lead)
    db.flush()
    with pytest.raises(IntegrityError, match="fk_enquiries_workspace_id_lead_id_leads"):
        add_enquiry(db, workspace, lead_id=lead.id)


def test_an_enquiry_has_one_active_workflow_at_a_time(db: Session, workspace: Workspace) -> None:
    enquiry = add_enquiry(db, workspace)
    for _ in range(2):
        db.add(WorkflowRun(workspace_id=workspace.id, enquiry_id=enquiry.id))
    with pytest.raises(IntegrityError, match="uq_workflow_runs_active_enquiry"):
        db.flush()


@pytest.mark.parametrize(
    ("status", "decided_at"),
    [(ProposalStatus.APPROVED, None), (ProposalStatus.PENDING, datetime(2026, 1, 1, tzinfo=UTC))],
)
def test_a_decision_must_record_who_and_when(
    db: Session, workspace: Workspace, status: ProposalStatus, decided_at: datetime | None
) -> None:
    db.add(
        Proposal(
            workspace_id=workspace.id,
            kind=ProposalKind.SEND_REPLY,
            proposed_by="response_agent",
            payload={},
            original_payload={},
            dedupe_key="k",
            status=status,
            decided_at=decided_at,
        )
    )
    with pytest.raises(IntegrityError, match="ck_proposals_decision_recorded"):
        db.flush()


@pytest.mark.parametrize("statement", [update(AuditEvent).values(action="x"), delete(AuditEvent)])
def test_audit_events_cannot_be_changed(
    db: Session, workspace: Workspace, statement: object
) -> None:
    db.add(
        AuditEvent(
            workspace_id=workspace.id,
            actor_type=ActorType.SYSTEM,
            actor_name="worker",
            action="test",
            entity_type="workspace",
            entity_id=uuid4(),
        )
    )
    db.flush()
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(statement)  # type: ignore[call-overload]


def test_invalid_enum_text_is_rejected_by_the_database(db: Session, workspace: Workspace) -> None:
    add_enquiry(db, workspace)
    with pytest.raises(IntegrityError, match="ck_enquiries_priority"):
        db.execute(text("UPDATE enquiries SET priority = 'urgent'"))
