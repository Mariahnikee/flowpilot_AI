"""The job queue, kept in the workflow_runs table.

A worker claims a run for a limited time. If it dies, the claim expires and another worker
takes over. `attempts` doubles as a claim number: a worker that lost its claim can no
longer change the run.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import exists, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    AgentRun,
    Enquiry,
    EnquiryStatus,
    Proposal,
    ProposalStatus,
    RunKind,
    RunStatus,
    StepStatus,
    ToolCall,
    WorkflowRun,
)
from app.services.follow_ups import list_overdue
from app.workflows.failures import Failure

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
RUN_TIMEOUT = timedelta(minutes=4)
# Longer than the timeout, so a claim never expires under a worker that is still going.
CLAIM_DURATION = RUN_TIMEOUT + timedelta(minutes=2)
FIRST_RETRY_DELAY = timedelta(seconds=20)


@dataclass(frozen=True)
class Claim:
    run_id: UUID
    workspace_id: UUID
    enquiry_id: UUID
    kind: RunKind
    attempt: int


def enqueue(
    db: Session, enquiry: Enquiry, *, daily_limit: int, kind: RunKind = RunKind.ENQUIRY
) -> WorkflowRun | None:
    """Adds a run to the caller's transaction. None means one is active or the limit is hit."""
    recent = db.scalar(
        select(func.count())
        .select_from(WorkflowRun)
        .where(
            WorkflowRun.workspace_id == enquiry.workspace_id,
            WorkflowRun.created_at > _now(db) - timedelta(days=1),
        )
    )
    if (recent or 0) >= daily_limit:
        logger.warning("daily_limit_reached", extra={"workspace_id": enquiry.workspace_id})
        return None
    run = WorkflowRun(workspace_id=enquiry.workspace_id, enquiry_id=enquiry.id, kind=kind)
    try:
        with db.begin_nested():
            db.add(run)
    except IntegrityError:
        return None  # uq_workflow_runs_active_enquiry: already queued or running.
    return run


def claim_next(db: Session) -> Claim | None:
    while True:
        now = _now(db)
        run = db.scalar(
            select(WorkflowRun)
            .where(
                or_(
                    (WorkflowRun.status == RunStatus.QUEUED) & (WorkflowRun.available_at <= now),
                    (WorkflowRun.status == RunStatus.RUNNING) & (WorkflowRun.locked_until < now),
                )
            )
            .order_by(WorkflowRun.available_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if run is None:
            db.rollback()
            return None
        if run.status is RunStatus.RUNNING:
            logger.warning("claim_expired", extra={"run_id": run.id, "attempt": run.attempts})
            _close_open_steps(db, run.id)
            if run.attempts >= MAX_ATTEMPTS:
                _fail(db, run, Failure("worker_lost", "Processing stopped unexpectedly.", False))
                db.commit()
                continue

        run.status = RunStatus.RUNNING
        run.attempts += 1
        run.started_at = run.started_at or now
        run.locked_until = now + CLAIM_DURATION
        if run.kind is RunKind.ENQUIRY:
            db.get_one(Enquiry, run.enquiry_id).status = EnquiryStatus.PROCESSING
        claim = Claim(run.id, run.workspace_id, run.enquiry_id, run.kind, run.attempts)
        db.commit()
        return claim


def mark_succeeded(db: Session, claim: Claim) -> bool:
    run = _claimed_run(db, claim)
    if run is None:
        return False
    run.status = RunStatus.SUCCEEDED
    run.finished_at = _now(db)
    run.locked_until = None
    run.error_code = run.error_message = None

    enquiry = db.get_one(Enquiry, run.enquiry_id, with_for_update=True)
    has_pending = db.scalar(
        select(
            exists().where(
                Proposal.enquiry_id == enquiry.id, Proposal.status == ProposalStatus.PENDING
            )
        )
    )
    if has_pending:
        enquiry.status = EnquiryStatus.AWAITING_APPROVAL
    elif run.kind is RunKind.ENQUIRY:
        enquiry.status = EnquiryStatus.COMPLETED
    db.commit()
    return True


def mark_failed(db: Session, claim: Claim, failure: Failure) -> bool:
    """Schedules a retry if that can help and attempts remain. Otherwise fails for good."""
    run = _claimed_run(db, claim)
    if run is None:
        return False
    _close_open_steps(db, run.id)
    if failure.retryable and run.attempts < MAX_ATTEMPTS:
        run.status = RunStatus.QUEUED
        run.available_at = _now(db) + FIRST_RETRY_DELAY * 3 ** (run.attempts - 1)
        run.locked_until = None
        run.error_code, run.error_message = failure.code, failure.message
    else:
        _fail(db, run, failure)
    db.commit()
    return True


def enqueue_follow_ups(db: Session, *, daily_limit: int) -> int:
    """Queues one follow-up run for each processed enquiry that is overdue for a reply.

    Only ever one per enquiry, so an ignored enquiry does not cost tokens for ever.
    """
    not_yet_followed_up = ~exists().where(
        WorkflowRun.enquiry_id == Enquiry.id,
        or_(
            WorkflowRun.kind == RunKind.FOLLOW_UP,
            WorkflowRun.status.in_([RunStatus.QUEUED, RunStatus.RUNNING]),
        ),
    )
    was_processed = exists().where(
        WorkflowRun.enquiry_id == Enquiry.id, WorkflowRun.status == RunStatus.SUCCEEDED
    )
    overdue = list_overdue(db, None, only=[not_yet_followed_up, was_processed], limit=50)
    queued = [
        enqueue(db, enquiry, daily_limit=daily_limit, kind=RunKind.FOLLOW_UP) for enquiry in overdue
    ]
    db.commit()
    return sum(run is not None for run in queued)


def _now(db: Session) -> datetime:
    """The database's clock. Workers on other machines may disagree about the time, and a
    worker running slow would not see new work, or would take over a run too early."""
    now: datetime = db.execute(select(func.clock_timestamp())).scalar_one()
    return now


def _claimed_run(db: Session, claim: Claim) -> WorkflowRun | None:
    run = db.scalar(
        select(WorkflowRun)
        .where(
            WorkflowRun.id == claim.run_id,
            WorkflowRun.status == RunStatus.RUNNING,
            WorkflowRun.attempts == claim.attempt,
        )
        .with_for_update()
    )
    if run is None:
        logger.warning("claim_lost", extra={"run_id": claim.run_id, "attempt": claim.attempt})
        db.rollback()
    return run


def _fail(db: Session, run: WorkflowRun, failure: Failure) -> None:
    run.status = RunStatus.FAILED
    run.finished_at = _now(db)
    run.locked_until = None
    run.error_code, run.error_message = failure.code, failure.message
    if run.kind is RunKind.ENQUIRY:
        db.get_one(Enquiry, run.enquiry_id).status = EnquiryStatus.FAILED


def _close_open_steps(db: Session, run_id: UUID) -> None:
    """Steps cut short by a crash or timeout must not look as if they are still going."""
    agent_runs = select(AgentRun.id).where(AgentRun.workflow_run_id == run_id)
    interrupted = {"status": StepStatus.FAILED, "error_message": "interrupted"}
    db.execute(
        update(ToolCall)
        .where(ToolCall.agent_run_id.in_(agent_runs), ToolCall.status == StepStatus.RUNNING)
        .values(interrupted)
    )
    db.execute(
        update(AgentRun)
        .where(AgentRun.workflow_run_id == run_id, AgentRun.status == StepStatus.RUNNING)
        .values(interrupted)
    )
