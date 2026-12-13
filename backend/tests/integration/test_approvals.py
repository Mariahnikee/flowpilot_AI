"""From a waiting proposal to its effect: who may decide, and that it happens once."""

from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from threading import Barrier
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, text, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import AppError
from app.delivery import outbox
from app.delivery.email import MaybeSent, NotSent, OutgoingEmail
from app.models import (
    AuditEvent,
    Enquiry,
    EnquiryChannel,
    EnquiryStatus,
    FollowUpTask,
    Lead,
    LeadStatus,
    Membership,
    MessageStatus,
    OutboxMessage,
    Proposal,
    ProposalKind,
    ProposalStatus,
    Role,
    User,
    Workspace,
)
from app.services import approvals
from app.services.auth import AuthContext
from app.workflows import queue

pytestmark = pytest.mark.integration

Sessions = sessionmaker[Session]
EMAIL = {"to_email": "dan@example.com", "subject": "Your kitchen", "body": "Hi Dan, thanks."}


@dataclass
class FakeSender:
    """Records what it is given. `outcomes` are raised first, one per attempt."""

    outcomes: list[Exception] = field(default_factory=list)
    attempts: list[OutgoingEmail] = field(default_factory=list)
    name: str = "fake"

    def send(self, email: OutgoingEmail) -> None:
        self.attempts.append(email)
        if self.outcomes:
            raise self.outcomes.pop(0)


@dataclass
class Review:
    client: TestClient
    db: Session
    workspace_id: UUID
    enquiry_id: UUID

    def propose(self, kind: str = "send_reply", payload: dict[str, Any] | None = None) -> UUID:
        data = payload or EMAIL
        proposal = Proposal(
            workspace_id=self.workspace_id,
            enquiry_id=self.enquiry_id,
            kind=ProposalKind(kind),
            proposed_by="response_agent",
            rationale="They asked.",
            payload=data,
            original_payload=data,
            dedupe_key=str(uuid4()),
        )
        self.db.add(proposal)
        self.db.commit()
        return proposal.id

    def post(self, proposal_id: UUID, path: str, **body: Any) -> Any:
        return self.client.post(f"/api/proposals/{proposal_id}/{path}", json=body)

    def get(self, proposal_id: UUID) -> Any:
        return self.client.get(f"/api/proposals/{proposal_id}").json()

    def enquiry_status(self) -> str:
        self.db.expire_all()
        return self.db.get_one(Enquiry, self.enquiry_id).status

    def set_role(self, role: Role) -> None:
        self.db.execute(
            update(Membership).where(Membership.workspace_id == self.workspace_id).values(role=role)
        )
        self.db.commit()

    def count(self, model: type[Any]) -> int:
        return self.db.scalar(select(func.count()).select_from(model)) or 0

    def actions(self) -> list[str]:
        return list(
            self.db.scalars(
                select(AuditEvent.action)
                .where(AuditEvent.entity_type == "proposal")
                .order_by(AuditEvent.created_at)
            )
        )


@pytest.fixture
def review(sign_up: Callable[[str], TestClient], db: Session) -> Review:
    client = sign_up("ada@example.com")
    workspace_id = db.scalars(select(Workspace.id)).one()
    enquiry = Enquiry(
        workspace_id=workspace_id,
        channel=EnquiryChannel.EMAIL,
        subject="Kitchen",
        body="Hello",
        customer_email="dan@example.com",
        status=EnquiryStatus.AWAITING_APPROVAL,
    )
    db.add(enquiry)
    db.commit()
    return Review(client, db, workspace_id, enquiry.id)


def make_due(db: Session) -> None:
    db.execute(update(OutboxMessage).values(available_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()


# Deciding


def test_approved_reply_is_sent_once_exactly_as_reviewed(
    review: Review, sessions: Sessions
) -> None:
    proposal_id = review.propose()
    sender = FakeSender()
    assert outbox.deliver_next(sessions, sender) is False  # Nothing leaves before approval.

    approved = review.post(proposal_id, "approve", version=1).json()
    assert approved["status"] == "approved"
    assert approved["decided_by_name"] == "Test Person"
    assert approved["decided_at"] is not None
    assert approved["delivery"]["status"] == "queued"
    assert review.enquiry_status() == "awaiting_approval"  # Not finished until it is sent.

    assert outbox.deliver_next(sessions, sender) is True
    assert outbox.deliver_next(sessions, sender) is False
    sent = sender.attempts[0]
    assert len(sender.attempts) == 1
    assert (sent.to_email, sent.subject, sent.body) == tuple(EMAIL.values())

    result = review.get(proposal_id)
    assert (result["status"], result["delivery"]["status"]) == ("executed", "sent")
    assert result["delivery"]["delivered_via"] == "fake"
    assert review.enquiry_status() == "completed"
    assert review.actions() == ["proposal.approved", "email.sent"]


def test_rejected_proposal_has_no_effect(review: Review, sessions: Sessions) -> None:
    proposal_id = review.propose()
    result = review.post(proposal_id, "reject", version=1, note="Wrong tone").json()
    assert (result["status"], result["decision_note"]) == ("rejected", "Wrong tone")
    assert review.count(OutboxMessage) == 0
    assert outbox.deliver_next(sessions, FakeSender()) is False
    assert review.enquiry_status() == "completed"


@pytest.mark.parametrize("second", ["approve", "reject"])
@pytest.mark.parametrize("first", ["approve", "reject"])
def test_a_decision_is_final(review: Review, first: str, second: str) -> None:
    proposal_id = review.propose()
    assert review.post(proposal_id, first, version=1).status_code == 200
    again = review.post(proposal_id, second, version=1)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "already_decided"
    assert review.count(OutboxMessage) == (1 if first == "approve" else 0)


def test_approving_a_task_creates_it(review: Review) -> None:
    payload = {"title": "Call Dan", "notes": "", "due_at": "2027-01-04T09:00:00Z"}
    proposal_id = review.propose("create_follow_up_task", payload)
    assert review.count(FollowUpTask) == 0
    assert review.post(proposal_id, "approve", version=1).json()["status"] == "executed"
    task = review.db.scalars(select(FollowUpTask)).one()
    assert (task.title, task.proposal_id, task.enquiry_id) == (
        "Call Dan",
        proposal_id,
        review.enquiry_id,
    )


def propose_lead_won(review: Review) -> tuple[Lead, UUID]:
    lead = Lead(
        workspace_id=review.workspace_id,
        full_name="Dan",
        email="dan@example.com",
        status=LeadStatus.QUALIFIED,
    )
    review.db.add(lead)
    review.db.commit()
    payload = {"lead_id": str(lead.id), "from_status": "qualified", "to_status": "won"}
    return lead, review.propose("update_lead_status", payload)


def test_approving_a_lead_change_applies_it(review: Review) -> None:
    lead, proposal_id = propose_lead_won(review)
    assert review.post(proposal_id, "approve", version=1).json()["status"] == "executed"
    review.db.expire_all()
    assert lead.status == "won"


def test_outdated_lead_change_is_refused_and_stays_undecided(review: Review) -> None:
    lead, proposal_id = propose_lead_won(review)
    lead.status = LeadStatus.LOST
    review.db.commit()
    response = review.post(proposal_id, "approve", version=1)
    assert (response.status_code, response.json()["error"]["code"]) == (409, "lead_changed")
    review.db.expire_all()
    assert lead.status == "lost"
    assert review.get(proposal_id)["status"] == "pending"
    assert review.actions() == []  # The refused approval left no trace of having happened.
    assert review.post(proposal_id, "reject", version=1).status_code == 200


def test_enquiry_completes_only_after_the_last_proposal(review: Review) -> None:
    reply = review.propose()
    task = review.propose(
        "create_follow_up_task", {"title": "Call", "notes": "", "due_at": "2027-01-04T09:00:00Z"}
    )
    review.post(task, "approve", version=1)
    assert review.enquiry_status() == "awaiting_approval"
    review.post(reply, "reject", version=1)
    assert review.enquiry_status() == "completed"
    # A new draft can be requested after rejecting one.
    assert review.client.post(f"/api/enquiries/{review.enquiry_id}/process").status_code == 202


def test_approval_during_a_run_does_not_complete_the_enquiry_early(review: Review) -> None:
    enquiry = review.db.get_one(Enquiry, review.enquiry_id)
    assert queue.enqueue(review.db, enquiry, daily_limit=10)
    review.db.commit()
    claim = queue.claim_next(review.db)
    assert claim
    review.post(review.propose(), "approve", version=1)
    queue.mark_succeeded(review.db, claim)
    assert review.enquiry_status() == "awaiting_approval"  # The email is still waiting.


# Editing


def test_edited_text_is_what_gets_sent_and_the_draft_is_kept(
    review: Review, sessions: Sessions
) -> None:
    proposal_id = review.propose()
    edited = review.client.patch(
        f"/api/proposals/{proposal_id}", json={"version": 1, "changes": {"body": "Better."}}
    ).json()
    assert (edited["version"], edited["payload"]["body"]) == (2, "Better.")
    assert edited["original_payload"]["body"] == EMAIL["body"]

    # Approving the version that was replaced would send text nobody agreed to.
    stale = review.post(proposal_id, "approve", version=1)
    assert (stale.status_code, stale.json()["error"]["code"]) == (409, "proposal_changed")
    assert review.post(proposal_id, "approve", version=2).status_code == 200
    sender = FakeSender()
    outbox.deliver_next(sessions, sender)
    assert sender.attempts[0].body == "Better."
    late = review.client.patch(
        f"/api/proposals/{proposal_id}", json={"version": 2, "changes": {"body": "Too late"}}
    )
    assert late.status_code == 409


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"to_email": "eve@evil.example"}, "not_editable"),
        ({"surprise": 1}, "not_editable"),
        ({"subject": "Hi\nBcc: eve@evil.example"}, "invalid_proposal"),
        ({"body": "Hi {{first_name}}"}, "invalid_proposal"),
        ({"body": ""}, "invalid_proposal"),
    ],
)
def test_unsafe_edits_are_refused(review: Review, changes: dict[str, Any], code: str) -> None:
    proposal_id = review.propose()
    response = review.client.patch(
        f"/api/proposals/{proposal_id}", json={"version": 1, "changes": changes}
    )
    assert (response.status_code, response.json()["error"]["code"]) == (422, code)
    assert review.get(proposal_id)["payload"] == EMAIL


# Permissions


def test_members_may_edit_but_not_decide(review: Review) -> None:
    proposal_id = review.propose()
    review.set_role(Role.MEMBER)
    decisions: list[tuple[str, dict[str, Any]]] = [
        ("approve", {"version": 1}),
        ("reject", {"version": 1}),
        ("delivery", {"action": "resend"}),
    ]
    for action, body in decisions:
        assert review.post(proposal_id, action, **body).status_code == 403
    assert review.get(proposal_id)["status"] == "pending"
    edit = review.client.patch(
        f"/api/proposals/{proposal_id}", json={"version": 1, "changes": {"body": "Hi"}}
    )
    assert edit.status_code == 200


def test_other_workspaces_cannot_see_or_decide(
    review: Review, sign_up: Callable[[str], TestClient], new_client: Callable[[], TestClient]
) -> None:
    proposal_id = review.propose()
    review.post(proposal_id, "reject", version=1)
    proposal_id = review.propose()
    eve = sign_up("eve@example.com")
    url = f"/api/proposals/{proposal_id}"
    assert eve.get(url).status_code == 404
    assert eve.patch(url, json={"version": 1, "changes": {"body": "x"}}).status_code == 404
    assert eve.post(f"{url}/approve", json={"version": 1}).status_code == 404
    assert eve.post(f"{url}/reject", json={"version": 1}).status_code == 404
    assert eve.post(f"{url}/delivery", json={"action": "resend"}).status_code == 404
    assert eve.get("/api/proposals").json()["total"] == 0
    assert "proposal.rejected" not in eve.get("/api/audit-events").text
    assert new_client().post(f"{url}/approve", json={"version": 1}).status_code == 401
    assert review.get(proposal_id)["status"] == "pending"


def test_lists_can_be_filtered_and_audit_names_the_person(review: Review) -> None:
    rejected = review.propose()
    review.post(rejected, "reject", version=1)
    review.propose()
    pending = review.client.get("/api/proposals", params={"status": "pending"}).json()
    assert pending["total"] == 1
    assert pending["items"][0]["enquiry"]["subject"] == "Kitchen"
    events = review.client.get("/api/audit-events", params={"entity_id": str(rejected)}).json()
    assert [(e["actor_name"], e["action"]) for e in events["items"]] == [
        ("Test Person", "proposal.rejected")
    ]


# Delivery problems


def approve_reply(review: Review) -> UUID:
    proposal_id = review.propose()
    assert review.post(proposal_id, "approve", version=1).status_code == 200
    return proposal_id


def test_temporary_failure_is_retried_later(review: Review, sessions: Sessions) -> None:
    proposal_id = approve_reply(review)
    sender = FakeSender([NotSent("Busy.", retryable=True)])
    outbox.deliver_next(sessions, sender)
    assert outbox.deliver_next(sessions, sender) is False  # It waits first.
    make_due(review.db)
    outbox.deliver_next(sessions, sender)
    assert review.get(proposal_id)["status"] == "executed"
    assert len({email.id for email in sender.attempts}) == 1  # Same ID on both attempts.


def test_delivery_gives_up_and_a_person_can_resend(review: Review, sessions: Sessions) -> None:
    proposal_id = approve_reply(review)
    sender = FakeSender([NotSent("Busy.", retryable=True)] * outbox.MAX_ATTEMPTS)
    for _ in range(outbox.MAX_ATTEMPTS):
        make_due(review.db)
        assert outbox.deliver_next(sessions, sender)
    make_due(review.db)
    assert outbox.deliver_next(sessions, sender) is False
    result = review.get(proposal_id)
    assert (result["status"], result["error_message"]) == ("failed", "Busy.")
    assert review.enquiry_status() == "awaiting_approval"

    # It is known not to have been sent, so it cannot be confirmed as sent.
    assert review.post(proposal_id, "delivery", action="confirm_sent").status_code == 409
    assert review.post(proposal_id, "delivery", action="resend").status_code == 200
    assert outbox.deliver_next(sessions, sender)
    assert review.get(proposal_id)["status"] == "executed"
    assert review.enquiry_status() == "completed"


@pytest.mark.parametrize("problem", [MaybeSent(), RuntimeError("a bug in the sender")])
def test_uncertain_delivery_is_never_repeated_automatically(
    review: Review, sessions: Sessions, problem: Exception
) -> None:
    proposal_id = approve_reply(review)
    sender = FakeSender([problem])
    outbox.deliver_next(sessions, sender)
    make_due(review.db)
    assert outbox.deliver_next(sessions, sender) is False
    assert len(sender.attempts) == 1
    assert review.get(proposal_id)["delivery"]["status"] == "unknown"

    result = review.post(proposal_id, "delivery", action="confirm_sent").json()
    assert (result["status"], result["delivery"]["delivered_via"]) == (
        "executed",
        "confirmed_by_person",
    )
    assert review.enquiry_status() == "completed"


def test_failed_email_can_be_closed(review: Review, sessions: Sessions) -> None:
    proposal_id = approve_reply(review)
    outbox.deliver_next(sessions, FakeSender([NotSent("No such address.", retryable=False)]))
    assert review.post(proposal_id, "delivery", action="dismiss").json()["status"] == "rejected"
    assert review.enquiry_status() == "completed"
    assert review.post(proposal_id, "delivery", action="resend").status_code == 409
    assert review.actions() == ["proposal.approved", "email.failed", "email.dismiss"]


def expire(db: Session) -> None:
    """Pretends the worker's claim ran out, without changing which claim it is."""
    db.execute(
        update(OutboxMessage).values(
            locked_until=OutboxMessage.locked_until - outbox.CLAIM_DURATION * 2
        )
    )
    db.commit()


def test_worker_crash_while_sending_needs_a_person(
    review: Review, sessions: Sessions, db: Session
) -> None:
    proposal_id = approve_reply(review)
    with sessions() as session:
        assert outbox.claim_next(session)
    sender = FakeSender()
    assert outbox.deliver_next(sessions, sender) is False  # Another worker has it.
    expire(db)
    assert outbox.deliver_next(sessions, sender) is False
    assert sender.attempts == []
    assert review.get(proposal_id)["delivery"]["status"] == "unknown"


def test_slow_worker_cannot_overwrite_a_newer_attempt(
    review: Review, sessions: Sessions, db: Session
) -> None:
    proposal_id = approve_reply(review)
    with sessions() as session:
        old = outbox.claim_next(session)
        assert old
        expire(db)
        assert outbox.claim_next(session) is None
        review.post(proposal_id, "delivery", action="resend")
        new = outbox.claim_next(session)
        assert new
        assert outbox.finish(session, old, MessageStatus.FAILED, error="late") is False
        assert outbox.finish(session, new, MessageStatus.SENT, via="fake") is True
    assert review.get(proposal_id)["status"] == "executed"


def test_message_without_an_approval_is_never_sent(review: Review, sessions: Sessions) -> None:
    """Even if a bug put one in the outbox."""
    proposal_id = review.propose()
    review.db.add(
        OutboxMessage(
            workspace_id=review.workspace_id,
            proposal_id=proposal_id,
            to_email="dan@example.com",
            subject="x",
            body="x",
        )
    )
    review.db.commit()
    sender = FakeSender()
    assert outbox.deliver_next(sessions, sender) is False
    assert sender.attempts == []


# Several people and workers at once, on separate real connections


@pytest.fixture
def real_sessions(engine: Engine) -> Iterator[Sessions]:
    yield sessionmaker(engine, expire_on_commit=False)
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE workspaces, users CASCADE"))


def test_simultaneous_decisions_and_deliveries_happen_once(real_sessions: Sessions) -> None:
    people = 6
    with real_sessions() as db:
        workspace = Workspace(name="Race")
        users = [
            User(email=f"p{n}@example.com", full_name=f"P{n}", password_hash="x")
            for n in range(people)
        ]
        db.add_all([workspace, *users])
        db.flush()
        enquiry = Enquiry(
            workspace_id=workspace.id,
            channel=EnquiryChannel.EMAIL,
            subject="x",
            body="x",
            status=EnquiryStatus.AWAITING_APPROVAL,
        )
        db.add(enquiry)
        db.flush()
        proposal = Proposal(
            workspace_id=workspace.id,
            enquiry_id=enquiry.id,
            kind=ProposalKind.SEND_REPLY,
            proposed_by="response_agent",
            payload=EMAIL,
            original_payload=EMAIL,
            dedupe_key="race",
        )
        db.add(proposal)
        db.commit()

    barrier = Barrier(people)

    def decide(number: int) -> str:
        auth = AuthContext(user=users[number], workspace=workspace, role=Role.OWNER)
        with real_sessions() as db:
            barrier.wait()
            try:
                if number % 2:
                    approvals.reject(db, auth, proposal.id, version=1, note=None)
                    return "rejected"
                approvals.approve(db, auth, proposal.id, version=1)
                return "approved"
            except AppError as exc:
                return exc.code

    sender = FakeSender()
    with ThreadPoolExecutor(people) as pool:
        results = list(pool.map(decide, range(people)))
        list(pool.map(lambda _: outbox.deliver_next(real_sessions, sender), range(people)))

    assert results.count("already_decided") == people - 1
    expected = 1 if "approved" in results else 0
    with real_sessions() as db:
        assert db.scalar(select(func.count()).select_from(OutboxMessage)) == expected
        decided = db.get_one(Proposal, proposal.id).status
    assert len(sender.attempts) == expected
    assert decided is (ProposalStatus.EXECUTED if expected else ProposalStatus.REJECTED)


def test_simultaneous_approvals_send_one_email(real_sessions: Sessions) -> None:
    """Like above, but everyone approves, so exactly one email must go out."""
    with real_sessions() as db:
        workspace = Workspace(name="Race")
        user = User(email="p@example.com", full_name="P", password_hash="x")
        db.add_all([workspace, user])
        db.flush()
        proposal = Proposal(
            workspace_id=workspace.id,
            kind=ProposalKind.SEND_REPLY,
            proposed_by="response_agent",
            payload=EMAIL,
            original_payload=EMAIL,
            dedupe_key="race",
        )
        db.add(proposal)
        db.commit()
    barrier = Barrier(5)

    def approve(_: int) -> bool:
        auth = AuthContext(user=user, workspace=workspace, role=Role.OWNER)
        with real_sessions() as db:
            barrier.wait()
            try:
                approvals.approve(db, auth, proposal.id, version=1)
            except AppError:
                return False
            return True

    sender = FakeSender()
    with ThreadPoolExecutor(5) as pool:
        assert sum(pool.map(approve, range(5))) == 1
        list(pool.map(lambda _: outbox.deliver_next(real_sessions, sender), range(5)))
    assert len(sender.attempts) == 1
