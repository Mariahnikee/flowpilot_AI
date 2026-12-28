import asyncio
import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from threading import Barrier
from typing import Any

import pytest
from agents import Agent, RunConfig, Runner
from agents.testing import ScriptedModel, assistant_message, function_call
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import NoResultFound
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    AgentRun,
    AuditEvent,
    Enquiry,
    EnquiryCategory,
    EnquiryChannel,
    EnquiryStatus,
    FollowUpTask,
    Lead,
    LeadStatus,
    Level,
    MessageStatus,
    OutboxMessage,
    Proposal,
    ProposalKind,
    StepStatus,
    ToolCall,
    User,
    WorkflowRun,
    Workspace,
)
from app.services.follow_ups import list_overdue
from app.services.leads import find_matches
from app.tools.registry import TOOLS_BY_AGENT
from app.tools.scope import RunContext

pytestmark = pytest.mark.integration

CREATE = {"full_name": "Dan Frost", "company": None, "notes": "Wants a new kitchen."}
EMAIL = {"subject": "Your kitchen", "body": "Hi Dan, thanks for writing.", "rationale": "Reply."}
TASK = {"title": "Call Dan", "notes": "", "due_in_days": 2, "rationale": "No email address."}


@dataclass
class Case:
    """One enquiry being processed, and a way to call tools as an agent would."""

    context: RunContext
    enquiry_id: Any

    def call(self, tool_name: str, args: dict[str, Any] | str | None = None) -> dict[str, Any]:
        agent, tool = next(
            (agent, tool)
            for agent, tools in TOOLS_BY_AGENT.items()
            for tool in tools
            if tool.name == tool_name
        )
        raw = args if isinstance(args, str) else json.dumps(args or {})
        return tool.run(self.context, agent_name=agent, raw_args=raw)


def make_case(
    sessions: sessionmaker[Session], *, workspace: Workspace | None = None, **enquiry: Any
) -> Case:
    with sessions() as db:
        if workspace is None:
            workspace = Workspace(name="One")
            db.add(workspace)
            db.flush()
        values: dict[str, Any] = {
            "channel": EnquiryChannel.EMAIL,
            "subject": "Kitchen",
            "body": "Hello",
            "customer_email": "dan@example.com",
        }
        item = Enquiry(workspace_id=workspace.id, **(values | enquiry))
        db.add(item)
        db.flush()
        run = WorkflowRun(workspace_id=workspace.id, enquiry_id=item.id)
        db.add(run)
        db.flush()
        agent_runs = {
            name: AgentRun(
                workspace_id=workspace.id, workflow_run_id=run.id, agent_name=name, model="test"
            )
            for name in TOOLS_BY_AGENT
        }
        db.add_all(agent_runs.values())
        db.flush()
        context = RunContext(
            sessions=sessions,
            workspace_id=workspace.id,
            enquiry_id=item.id,
            workflow_run_id=run.id,
            agent_run_ids={name: agent_run.id for name, agent_run in agent_runs.items()},
        )
        db.commit()
        return Case(context, item.id)


@pytest.fixture
def workspace(db: Session) -> Workspace:
    item = Workspace(name="One")
    db.add(item)
    db.commit()
    return item


def last_call(db: Session) -> ToolCall:
    return db.scalars(select(ToolCall).order_by(ToolCall.created_at.desc()).limit(1)).one()


# Leads


def test_create_lead_uses_the_enquirys_contact_details(
    sessions: sessionmaker[Session], db: Session
) -> None:
    case = make_case(sessions, customer_name="Daniel Frost", customer_phone="+44 20 7946 0199")
    result = case.call("create_lead", CREATE)

    assert result["ok"] and result["created"]
    lead = db.scalars(select(Lead)).one()
    assert (lead.full_name, lead.email, lead.phone) == (
        "Daniel Frost",  # From the form, not the model's "Dan Frost".
        "dan@example.com",
        "+442079460199",
    )
    assert db.get_one(Enquiry, case.enquiry_id).lead_id == lead.id
    event = db.scalars(select(AuditEvent)).one()
    assert (event.action, event.actor_name) == ("lead.created", "lead_management_agent")


def test_second_enquiry_from_the_same_email_links_the_existing_lead(
    sessions: sessionmaker[Session], db: Session, workspace: Workspace
) -> None:
    make_case(sessions, workspace=workspace).call("create_lead", CREATE)
    second = make_case(sessions, workspace=workspace)

    matches = second.call("check_duplicate_leads")["matches"]
    assert [match["match"] for match in matches] == ["same_person"]
    assert second.call("create_lead", CREATE)["created"] is False
    assert db.scalar(select(func.count()).select_from(Lead)) == 1


def test_shared_phone_alone_does_not_merge_two_people(
    sessions: sessionmaker[Session], db: Session, workspace: Workspace
) -> None:
    phone = {"customer_phone": "020 7946 0101"}
    first = make_case(sessions, workspace=workspace, **phone)
    first.call("create_lead", CREATE)

    colleague = make_case(
        sessions,
        workspace=workspace,
        customer_email="kim@example.com",
        customer_name="Kim Ode",
        customer_phone="(020) 7946-0101",
    )
    matches = colleague.call("check_duplicate_leads")["matches"]
    assert [match["match"] for match in matches] == ["same_phone_only"]
    assert colleague.call("create_lead", CREATE)["created"] is True

    same_person = make_case(
        sessions, workspace=workspace, customer_email=None, customer_name="dan frost", **phone
    )
    assert same_person.call("create_lead", CREATE)["created"] is False
    assert db.scalar(select(func.count()).select_from(Lead)) == 2


def test_duplicates_in_another_workspace_are_not_visible(sessions: sessionmaker[Session]) -> None:
    make_case(sessions).call("create_lead", CREATE)
    other = make_case(sessions)
    assert other.call("check_duplicate_leads")["matches"] == []
    assert other.call("create_lead", CREATE)["created"] is True


@pytest.mark.parametrize(
    ("enquiry", "args", "code"),
    [
        ({"customer_email": None}, CREATE, "no_contact_details"),
        ({}, CREATE | {"full_name": None}, "name_unknown"),
    ],
)
def test_lead_needs_contact_details_and_a_name(
    sessions: sessionmaker[Session], enquiry: dict[str, Any], args: dict[str, Any], code: str
) -> None:
    result = make_case(sessions, **enquiry).call("create_lead", args)
    assert result["error"]["code"] == code


def test_update_lead_fills_gaps_but_never_overwrites(
    sessions: sessionmaker[Session], db: Session
) -> None:
    case = make_case(sessions)
    assert case.call("get_lead")["error"]["code"] == "no_lead"
    case.call("create_lead", CREATE)
    case.call("update_lead", {"company": "Frost Ltd", "note": "Moving in February."})
    result = case.call("update_lead", {"company": "Evil Corp", "note": "Moving in February."})

    assert result["changed"] == []
    lead = db.scalars(select(Lead)).one()
    assert lead.company == "Frost Ltd"
    assert lead.notes == "Wants a new kitchen.\n\nMoving in February."


@pytest.mark.parametrize(
    ("start", "target", "outcome"),
    [
        (LeadStatus.NEW, "qualified", "changed"),
        (LeadStatus.CONTACTED, "contacted", "unchanged"),
        (LeadStatus.QUALIFIED, "won", "waiting_for_approval"),
        (LeadStatus.NEW, "lost", "waiting_for_approval"),
        (LeadStatus.LOST, "qualified", "waiting_for_approval"),
        (LeadStatus.QUALIFIED, "contacted", "waiting_for_approval"),
    ],
)
def test_status_changes_that_matter_wait_for_a_person(
    sessions: sessionmaker[Session], db: Session, start: LeadStatus, target: str, outcome: str
) -> None:
    case = make_case(sessions)
    case.call("create_lead", CREATE)
    lead = db.scalars(select(Lead)).one()
    lead.status = start
    db.commit()

    result = case.call("update_lead_status", {"status": target, "reason": "They said so."})
    assert result["outcome"] == outcome
    db.expire_all()
    assert lead.status == (target if outcome == "changed" else start)
    assert len(db.scalars(select(Proposal)).all()) == (outcome == "waiting_for_approval")


# Proposals


def test_reply_waits_for_approval_and_goes_only_to_the_customer(
    sessions: sessionmaker[Session], db: Session
) -> None:
    case = make_case(sessions)
    assert case.call("propose_reply", EMAIL)["outcome"] == "waiting_for_approval"

    proposal = db.scalars(select(Proposal)).one()
    assert proposal.kind == ProposalKind.SEND_REPLY
    assert proposal.status == "pending"
    assert proposal.payload["to_email"] == "dan@example.com"
    assert proposal.proposed_by == "response_agent"
    assert db.scalars(select(OutboxMessage)).all() == []  # Nothing was queued to send.


def test_model_cannot_redirect_a_reply(sessions: sessionmaker[Session], db: Session) -> None:
    result = make_case(sessions).call("propose_reply", EMAIL | {"to_email": "evil@example.com"})
    assert result["error"]["code"] == "invalid_arguments"
    assert db.scalars(select(Proposal)).all() == []


def test_follow_up_task_is_only_a_proposal(sessions: sessionmaker[Session], db: Session) -> None:
    result = make_case(sessions).call("propose_follow_up_task", TASK)
    due = datetime.fromisoformat(result["due_at"]) - datetime.now(UTC)
    assert timedelta(days=1, hours=23) < due <= timedelta(days=2)
    assert db.scalars(select(FollowUpTask)).all() == []


def test_reply_needs_an_address(sessions: sessionmaker[Session]) -> None:
    case = make_case(sessions, customer_email=None, customer_phone="020 7946 0101")
    assert case.call("propose_reply", EMAIL)["error"]["code"] == "no_email_address"
    assert case.call("propose_follow_up_task", TASK)["ok"]


def test_retries_and_second_runs_do_not_add_competing_drafts(
    sessions: sessionmaker[Session], db: Session
) -> None:
    case = make_case(sessions)
    case.call("propose_reply", EMAIL)
    assert case.call("propose_reply", EMAIL | {"body": "v2"})["outcome"] == "already_proposed"

    first_run = db.get_one(WorkflowRun, case.context.workflow_run_id)
    first_run.status = "failed"  # type: ignore[assignment]
    second_run = WorkflowRun(
        workspace_id=case.context.workspace_id, enquiry_id=case.context.enquiry_id
    )
    db.add(second_run)
    db.commit()
    rerun = Case(replace(case.context, workflow_run_id=second_run.id), case.enquiry_id)
    assert rerun.call("propose_reply", EMAIL)["outcome"] == "already_proposed"
    assert db.scalars(select(Proposal.payload["body"].astext)).all() == [EMAIL["body"]]


# Follow-up status and history


def send_reply(db: Session, case: Case) -> None:
    """Puts an approved, sent reply in place. The approval flow itself is stage 8."""
    user = User(email="a@example.com", full_name="A", password_hash="x")
    db.add(user)
    db.flush()
    proposal = db.scalars(select(Proposal)).one()
    proposal.status = "executed"  # type: ignore[assignment]
    proposal.decided_by_id, proposal.decided_at = user.id, datetime.now(UTC)
    db.add(
        OutboxMessage(
            workspace_id=proposal.workspace_id,
            proposal_id=proposal.id,
            to_email="dan@example.com",
            subject="s",
            body="b",
            status=MessageStatus.SENT,
            sent_at=datetime.now(UTC),
        )
    )
    db.commit()


def test_follow_up_email_is_refused_until_a_first_reply_was_sent(
    sessions: sessionmaker[Session], db: Session
) -> None:
    case = make_case(sessions)
    assert case.call("propose_follow_up_email", EMAIL)["error"]["code"] == "first_reply_not_sent"
    case.call("propose_reply", EMAIL)  # Waiting for approval, so still not sent.
    assert case.call("propose_follow_up_email", EMAIL)["error"]["code"] == "first_reply_not_sent"
    send_reply(db, case)
    assert case.call("propose_follow_up_email", EMAIL)["outcome"] == "waiting_for_approval"


@pytest.mark.parametrize(
    ("priority", "hours", "overdue"),
    [(Level.HIGH, 5, True), (Level.MEDIUM, 5, False), (None, 25, True), (Level.LOW, 25, False)],
)
def test_overdue_depends_on_priority(
    sessions: sessionmaker[Session], db: Session, priority: Level | None, hours: int, overdue: bool
) -> None:
    case = make_case(
        sessions, priority=priority, created_at=datetime.now(UTC) - timedelta(hours=hours)
    )
    assert case.call("get_follow_up_status")["is_overdue"] is overdue
    listed = list_overdue(db, case.context.workspace_id)
    assert [enquiry.id for enquiry in listed] == ([case.enquiry_id] if overdue else [])


def test_answered_closed_and_spam_enquiries_are_not_overdue(
    sessions: sessionmaker[Session], db: Session
) -> None:
    old = datetime.now(UTC) - timedelta(days=9)
    closed = make_case(sessions, created_at=old, status=EnquiryStatus.COMPLETED)
    spam = make_case(sessions, created_at=old, category=EnquiryCategory.SPAM)
    answered = make_case(sessions, created_at=old)
    answered.call("propose_reply", EMAIL)
    send_reply(db, answered)

    for case in (closed, spam, answered):
        assert case.call("get_follow_up_status")["is_overdue"] is False
        assert list_overdue(db, case.context.workspace_id) == []
    assert answered.call("get_follow_up_status")["first_reply_sent_at"]


def test_history_covers_this_customer_only(
    sessions: sessionmaker[Session], workspace: Workspace
) -> None:
    earlier = make_case(sessions, workspace=workspace, subject="First")
    earlier.call("create_lead", CREATE)
    earlier.call("propose_reply", EMAIL)
    make_case(
        sessions, workspace=workspace, subject="Someone else", customer_email="kim@example.com"
    )
    current = make_case(sessions, workspace=workspace, subject="Second")
    current.call("create_lead", CREATE)

    history = current.call("get_workflow_history")
    assert [item["subject"] for item in history["enquiries"]] == ["Second", "First"]
    assert [item["is_current"] for item in history["enquiries"]] == [True, False]
    assert [item["kind"] for item in history["proposals"]] == ["send_reply"]


# The runner


def test_successful_call_is_logged(sessions: sessionmaker[Session], db: Session) -> None:
    make_case(sessions).call("create_lead", CREATE)
    call = last_call(db)
    assert (call.tool_name, call.status, call.arguments) == (
        "create_lead",
        StepStatus.SUCCEEDED,
        CREATE,
    )
    assert call.result and call.result["created"] is True
    assert call.latency_ms is not None


@pytest.mark.parametrize(
    "raw", ["not json", "[]", "{}", '{"full_name": "a\\u0000b", "company": null, "notes": "x"}']
)
def test_bad_arguments_are_refused_and_logged(
    sessions: sessionmaker[Session], db: Session, raw: str
) -> None:
    result = make_case(sessions).call("create_lead", raw)
    assert result["error"]["code"] == "invalid_arguments"
    assert last_call(db).status == StepStatus.FAILED
    assert db.scalars(select(Lead)).all() == []


def test_crash_undoes_the_change_stops_the_run_and_hides_details(
    sessions: sessionmaker[Session], db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken_audit(*_: object, **__: object) -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr("app.services.leads.record_agent_action", broken_audit)
    case = make_case(sessions)
    with pytest.raises(RuntimeError):
        case.call("create_lead", CREATE)

    assert db.scalars(select(Lead)).all() == []  # No lead without its audit record.
    assert (last_call(db).status, last_call(db).error_message) == ("failed", "RuntimeError")


def test_tool_call_that_cannot_be_logged_does_not_run(
    sessions: sessionmaker[Session], db: Session
) -> None:
    case = make_case(sessions)
    case.context.agent_run_ids.clear()
    with pytest.raises(KeyError):
        case.call("create_lead", CREATE)
    assert db.scalars(select(Lead)).all() == []


@pytest.mark.parametrize("wrong_field", ["workspace_id", "enquiry_id", "workflow_run_id"])
def test_context_that_mixes_workspaces_stops_the_run(
    sessions: sessionmaker[Session], db: Session, wrong_field: str
) -> None:
    ours, theirs = make_case(sessions), make_case(sessions)
    swapped: dict[str, Any] = {wrong_field: getattr(theirs.context, wrong_field)}
    mixed = Case(replace(ours.context, **swapped), ours.enquiry_id)
    with pytest.raises(NoResultFound):
        mixed.call("create_lead", CREATE)
    assert db.scalars(select(Lead)).all() == []


async def run_agent(case: Case, name: str, model: ScriptedModel) -> str:
    agent = Agent[RunContext](
        name=name, model=model, tools=[tool.for_sdk() for tool in TOOLS_BY_AGENT[name]]
    )
    result = await Runner.run(
        agent, "Go", context=case.context, run_config=RunConfig(tracing_disabled=True)
    )
    return str(result.final_output)


def test_sdk_agent_recovers_from_a_refusal(sessions: sessionmaker[Session], db: Session) -> None:
    """A real SDK loop with scripted model output: no network, real tools and database."""
    model = ScriptedModel(
        [
            [function_call("propose_reply", EMAIL | {"body": "Regards, [Your Name]"}, call_id="1")],
            [function_call("propose_reply", EMAIL, call_id="2")],
            [assistant_message("Done")],
        ]
    )
    case = make_case(sessions)
    assert asyncio.run(run_agent(case, "response_agent", model)) == "Done"
    assert "unfilled placeholder" in str(model.calls[1].input)
    statuses = db.scalars(select(ToolCall.status).order_by(ToolCall.created_at)).all()
    assert statuses == [StepStatus.FAILED, StepStatus.SUCCEEDED]


def test_sdk_agent_cannot_call_another_agents_tool(
    sessions: sessionmaker[Session], db: Session
) -> None:
    model = ScriptedModel(
        [[function_call("create_lead", CREATE, call_id="1")], [assistant_message("Done")]]
    )
    case = make_case(sessions)
    with pytest.raises(Exception, match="create_lead"):
        asyncio.run(run_agent(case, "response_agent", model))
    assert db.scalars(select(Lead)).all() == []


@pytest.fixture
def committed_sessions(engine: Engine) -> Iterator[sessionmaker[Session]]:
    """Real, separate connections, which a race needs. Cleans up after itself."""
    yield sessionmaker(engine, expire_on_commit=False)
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE workspaces, users CASCADE"))


def test_parallel_workflows_create_one_lead(
    committed_sessions: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Hold every workflow at the worst moment: all have looked and found no lead, and
    # none has saved one. Without this the threads rarely overlap and the test proves little.
    barrier = Barrier(5, timeout=10)

    def find_then_wait(db: Session, enquiry: Enquiry) -> list[Lead]:
        found = find_matches(db, enquiry)
        barrier.wait()
        return found

    monkeypatch.setattr("app.services.leads.find_matches", find_then_wait)
    with committed_sessions() as db:
        workspace = Workspace(name="Race")
        db.add(workspace)
        db.commit()
    cases = [make_case(committed_sessions, workspace=workspace) for _ in range(5)]
    with ThreadPoolExecutor(len(cases)) as pool:
        results = list(pool.map(lambda case: case.call("create_lead", CREATE), cases))

    assert all(result["ok"] for result in results)
    assert sum(result["created"] for result in results) == 1
    with committed_sessions() as db:
        assert db.scalar(select(func.count()).select_from(Lead)) == 1
        assert len(set(db.scalars(select(Enquiry.lead_id)))) == 1
