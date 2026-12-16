"""Runs the agents and sends approved emails: `python -m app.worker`.

Several copies can run at once to go faster.
"""

import asyncio
import contextlib
import logging
import signal
import time
from collections.abc import Awaitable, Callable
from uuid import uuid4

from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.agents.provider import connect
from app.core.config import AiConnection, get_settings
from app.core.logging import configure_logging
from app.db.session import get_engine
from app.delivery import outbox
from app.delivery.email import EmailSender, make_sender
from app.services import system
from app.tools.scope import RunContext
from app.workflows import queue
from app.workflows.engine import WorkflowEngine
from app.workflows.failures import describe_failure

logger = logging.getLogger("app.worker")

IDLE_SECONDS = 2
FOLLOW_UP_SCAN_SECONDS = 300


async def run_next(sessions: sessionmaker[Session], engine: WorkflowEngine) -> bool:
    """Processes one run if there is one. Returns whether there was."""

    def claim_next() -> queue.Claim | None:
        with sessions() as db:
            return queue.claim_next(db)

    claim = await asyncio.to_thread(claim_next)
    if claim is None:
        return False

    context = RunContext(
        sessions=sessions,
        workspace_id=claim.workspace_id,
        enquiry_id=claim.enquiry_id,
        workflow_run_id=claim.run_id,
    )
    details = {"run_id": claim.run_id, "kind": claim.kind, "attempt": claim.attempt}
    logger.info("run_started", extra=details)
    failure = None
    try:
        async with asyncio.timeout(queue.RUN_TIMEOUT.total_seconds()):
            await engine.process(context, claim.kind)
    except Exception as exc:
        failure = describe_failure(exc)
        # The type only: exception text can contain customer data.
        details |= {"code": failure.code, "error_type": type(exc).__name__}

    def finish() -> None:
        with sessions() as db:
            if failure is None:
                queue.mark_succeeded(db, claim)
            else:
                queue.mark_failed(db, claim, failure)

    await asyncio.to_thread(finish)
    if failure is None:
        logger.info("run_succeeded", extra=details)
    else:
        logger.warning("run_failed", extra=details)
    return True


async def repeat(work: Callable[[], Awaitable[bool]], stop: asyncio.Event) -> None:
    """Calls `work` until stopped, pausing when it reports that there was nothing to do."""
    while not stop.is_set():
        try:
            if await work():
                continue
        except OperationalError:
            # Claims expire by themselves, so waiting for the database is enough.
            logger.error("database_unreachable")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), IDLE_SECONDS)


async def deliver_emails(
    sessions: sessionmaker[Session], sender: EmailSender, stop: asyncio.Event
) -> None:
    await repeat(lambda: asyncio.to_thread(outbox.deliver_next, sessions, sender), stop)


async def report_heartbeats(
    sessions: sessionmaker[Session], email_backend: str, ai_model: str | None, stop: asyncio.Event
) -> None:
    worker_id = uuid4()

    def beat() -> None:
        with sessions() as db:
            system.record_heartbeat(db, worker_id, email_backend=email_backend, ai_model=ai_model)

    def remove() -> None:
        with sessions() as db:
            system.remove_heartbeat(db, worker_id)

    while not stop.is_set():
        # The other loops report a database problem, so this one only waits.
        with contextlib.suppress(OperationalError):
            await asyncio.to_thread(beat)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), system.HEARTBEAT_SECONDS)
    with contextlib.suppress(OperationalError):
        await asyncio.to_thread(remove)


async def run_agents(
    sessions: sessionmaker[Session], engine: WorkflowEngine, stop: asyncio.Event, daily_limit: int
) -> None:
    def scan() -> int:
        with sessions() as db:
            return queue.enqueue_follow_ups(db, daily_limit=daily_limit)

    next_scan = 0.0

    async def work() -> bool:
        nonlocal next_scan
        if time.monotonic() >= next_scan:
            next_scan = time.monotonic() + FOLLOW_UP_SCAN_SECONDS
            if count := await asyncio.to_thread(scan):
                logger.info("follow_ups_queued", extra={"count": count})
        return await run_next(sessions, engine)

    await repeat(work, stop)


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)

    # Ctrl+C or a container stop finishes the current work first.
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signal_number in (signal.SIGINT, signal.SIGTERM):
        # Not loop.add_signal_handler: it does not exist on Windows.
        signal.signal(signal_number, lambda *_: loop.call_soon_threadsafe(stop.set))

    sessions = sessionmaker(get_engine(), expire_on_commit=False)
    sender = make_sender(settings)
    ai = settings.ai
    model = ai.model if ai else None
    logger.info("worker_started", extra={"email_backend": sender.name, "model": model})
    # Two separate loops, so a long agent run does not delay an approved email.
    async with asyncio.TaskGroup() as tasks:
        tasks.create_task(deliver_emails(sessions, sender, stop))
        tasks.create_task(report_heartbeats(sessions, sender.name, model, stop))
        if ai:
            limit = settings.workflow_daily_limit
            tasks.create_task(_run_connected_agents(ai, sessions, stop, limit))
        else:
            reason = f"{settings.ai_provider.value.upper()}_API_KEY is not set"
            logger.warning("agents_disabled", extra={"reason": reason})
    logger.info("worker_stopped")


async def _run_connected_agents(
    ai: AiConnection, sessions: sessionmaker[Session], stop: asyncio.Event, daily_limit: int
) -> None:
    async with connect(ai) as models:
        await run_agents(sessions, WorkflowEngine(lambda _: ai.model, models), stop, daily_limit)


if __name__ == "__main__":
    asyncio.run(main())
