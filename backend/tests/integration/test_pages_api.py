"""The data behind the app's pages: overview, leads, tasks, activity and worker status."""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    AgentRun,
    Enquiry,
    FollowUpTask,
    Lead,
    Proposal,
    ProposalKind,
    RunStatus,
    StepStatus,
    ToolCall,
    WorkerHeartbeat,
    WorkflowRun,
)
from app.worker import report_heartbeats

pytestmark = pytest.mark.integration

SignUp = Callable[[str], TestClient]


def add_enquiry(client: TestClient, subject: str = "Kitchen") -> UUID:
    body = {"subject": subject, "body": "Hello", "customer_email": "dan@example.com"}
    return UUID(client.post("/api/enquiries", json=body).json()["id"])


def the_run(db: Session, enquiry_id: UUID) -> WorkflowRun:
    return db.scalars(select(WorkflowRun).where(WorkflowRun.enquiry_id == enquiry_id)).one()


def add_proposal(db: Session, enquiry: Enquiry) -> Proposal:
    proposal = Proposal(
        workspace_id=enquiry.workspace_id,
        enquiry_id=enquiry.id,
        kind=ProposalKind.CREATE_FOLLOW_UP_TASK,
        proposed_by="follow_up_agent",
        payload={},
        original_payload={},
        dedupe_key=str(uuid4()),
    )
    db.add(proposal)
    db.commit()
    return proposal


def test_overview_of_an_empty_workspace_makes_no_claims(sign_up: SignUp) -> None:
    overview = sign_up("ada@example.com").get("/api/overview").json()
    assert overview.pop("success_rate") is None
    assert overview.pop("overdue") == []
    assert set(overview.values()) == {0}


def test_overview_counts_this_workspace_only(sign_up: SignUp, db: Session) -> None:
    ada, eve = sign_up("ada@example.com"), sign_up("eve@example.com")
    add_enquiry(eve)
    ids = [add_enquiry(ada, str(number)) for number in range(4)]
    for enquiry_id, status in zip(
        ids, (RunStatus.SUCCEEDED, RunStatus.SUCCEEDED, RunStatus.FAILED), strict=False
    ):
        the_run(db, enquiry_id).status = status
    db.commit()
    late = db.get_one(Enquiry, ids[0])
    late.created_at = datetime.now(UTC) - timedelta(days=2)
    add_proposal(db, late)

    overview = ada.get("/api/overview").json()
    assert [item["id"] for item in overview.pop("overdue")] == [str(ids[0])]
    assert overview.pop("success_rate") == pytest.approx(2 / 3)
    assert overview == {
        "total_enquiries": 4,
        "processed_enquiries": 2,
        "pending_approvals": 1,
        "delivery_problems": 0,
        "active_workflows": 1,
        "succeeded_workflows": 2,
        "failed_workflows": 1,
    }


def test_run_details_show_each_agent_and_tool_call(sign_up: SignUp, db: Session) -> None:
    ada, eve = sign_up("ada@example.com"), sign_up("eve@example.com")
    run = the_run(db, add_enquiry(ada))
    agent_run = AgentRun(
        workspace_id=run.workspace_id,
        workflow_run_id=run.id,
        agent_name="response_agent",
        model="m",
        status=StepStatus.SUCCEEDED,
        input_tokens=100,
        output_tokens=10,
        latency_ms=1500,
    )
    db.add(agent_run)
    db.flush()
    db.add(
        ToolCall(
            workspace_id=run.workspace_id,
            agent_run_id=agent_run.id,
            tool_name="propose_reply",
            arguments={"subject": "Hi"},
            status=StepStatus.BLOCKED,
        )
    )
    db.commit()

    details = ada.get(f"/api/workflow-runs/{run.id}").json()
    assert details["enquiry_subject"] == "Kitchen"
    assert details["agent_runs"][0]["tool_calls"][0]["tool_name"] == "propose_reply"
    assert ada.get("/api/workflow-runs", params={"status": "queued"}).json()["total"] == 1
    assert ada.get("/api/workflow-runs", params={"status": "failed"}).json()["total"] == 0
    listed = ada.get("/api/agent-runs", params={"agent_name": "response_agent"}).json()
    assert listed["items"][0]["enquiry_subject"] == "Kitchen"
    assert ada.get("/api/agent-summary").json() == [
        {
            "agent_name": "response_agent",
            "runs": 1,
            "succeeded": 1,
            "failed": 0,
            "average_latency_ms": 1500,
            "input_tokens": 100,
            "output_tokens": 10,
        }
    ]
    assert eve.get(f"/api/workflow-runs/{run.id}").status_code == 404
    assert eve.get("/api/agent-runs").json()["total"] == 0
    assert eve.get("/api/agent-summary").json() == []


def test_leads_can_be_searched_and_updated_by_their_workspace(sign_up: SignUp, db: Session) -> None:
    ada, eve = sign_up("ada@example.com"), sign_up("eve@example.com")
    workspace_id = ada.get("/api/workspace").json()["id"]
    lead = Lead(
        workspace_id=UUID(workspace_id), full_name="Dan 100%", email="dan@x.com", company="Frost"
    )
    db.add_all(
        [lead, Lead(workspace_id=UUID(workspace_id), full_name="Mia", email="mia@example.com")]
    )
    db.commit()

    def found(search: str) -> int:
        return int(ada.get("/api/leads", params={"search": search}).json()["total"])

    assert (found("DAN"), found("frost"), found("%"), found("_")) == (1, 1, 1, 0)

    url = f"/api/leads/{lead.id}"
    updated = ada.patch(url, json={"status": "won", "company": None}).json()
    assert (updated["status"], updated["company"], updated["full_name"]) == (
        "won",
        None,
        "Dan 100%",
    )
    events = ada.get("/api/audit-events", params={"entity_id": str(lead.id)}).json()["items"]
    assert {event["action"] for event in events} == {"lead.status_changed", "lead.updated"}
    assert ada.patch(url, json={"full_name": None}).status_code == 422
    assert ada.patch(url, json={"email": "new@x.com"}).status_code == 422
    assert eve.get(url).status_code == 404
    assert eve.patch(url, json={"status": "lost"}).status_code == 404


def test_tasks_can_be_completed_and_reopened(sign_up: SignUp, db: Session) -> None:
    ada, eve = sign_up("ada@example.com"), sign_up("eve@example.com")
    enquiry = db.get_one(Enquiry, add_enquiry(ada))
    task = FollowUpTask(
        workspace_id=enquiry.workspace_id,
        proposal_id=add_proposal(db, enquiry).id,
        enquiry_id=enquiry.id,
        title="Call Dan",
        due_at=datetime.now(UTC),
    )
    db.add(task)
    db.commit()
    url = f"/api/tasks/{task.id}"
    assert eve.patch(url, json={"status": "done"}).status_code == 404
    assert ada.patch(url, json={"status": "done"}).json()["status"] == "done"
    assert ada.get("/api/tasks", params={"status": "open"}).json()["total"] == 0
    assert ada.patch(url, json={"status": "open"}).json()["status"] == "open"


def test_enquiries_can_be_searched(sign_up: SignUp) -> None:
    ada = sign_up("ada@example.com")
    add_enquiry(ada, "Bathroom tiles")
    add_enquiry(ada, "Kitchen")

    def found(search: str) -> Any:
        return ada.get("/api/enquiries", params={"search": search}).json()["total"]

    assert (found("tiles"), found("dan@"), found("nothing")) == (1, 2, 0)


def test_worker_status_follows_the_worker(
    sign_up: SignUp, sessions: sessionmaker[Session], db: Session
) -> None:
    client = sign_up("ada@example.com")

    def status() -> Any:
        return client.get("/api/worker-status").json()

    offline = {"is_online": False, "email_backend": None, "ai_model": None}
    assert status() == offline

    async def run() -> Any:
        stop = asyncio.Event()
        task = asyncio.create_task(report_heartbeats(sessions, "file", None, stop))
        for _ in range(100):
            await asyncio.sleep(0.05)
            if status()["is_online"]:
                break
        seen = status()
        db.execute(
            update(WorkerHeartbeat).values(last_seen_at=datetime.now(UTC) - timedelta(minutes=2))
        )
        db.commit()
        crashed = status()
        stop.set()
        await task
        return seen, crashed

    seen, crashed = asyncio.run(run())
    assert seen == {"is_online": True, "email_backend": "file", "ai_model": None}
    assert crashed == offline
    assert db.scalars(select(WorkerHeartbeat)).all() == []  # A clean stop removes its row.
