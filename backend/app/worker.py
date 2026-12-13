"""Processes queued workflows: `python -m app.worker`. Run more copies to go faster."""

import asyncio
import contextlib
import logging
import signal
import sys
import time

from agents import OpenAIProvider
from openai import AsyncOpenAI
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import get_engine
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


async def run_forever(
    sessions: sessionmaker[Session], engine: WorkflowEngine, stop: asyncio.Event, daily_limit: int
) -> None:
    def scan() -> int:
        with sessions() as db:
            return queue.enqueue_follow_ups(db, daily_limit=daily_limit)

    next_scan = 0.0
    while not stop.is_set():
        try:
            if time.monotonic() >= next_scan:
                next_scan = time.monotonic() + FOLLOW_UP_SCAN_SECONDS
                if count := await asyncio.to_thread(scan):
                    logger.info("follow_ups_queued", extra={"count": count})
            if await run_next(sessions, engine):
                continue
        except OperationalError:
            # Claims expire by themselves, so waiting for the database is enough.
            logger.error("database_unreachable")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), IDLE_SECONDS)


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    key = settings.openai_api_key.get_secret_value() if settings.openai_api_key else ""
    if not key:
        sys.exit("OPENAI_API_KEY is not set, so the agents cannot run. Add it to .env.")

    # Ctrl+C or a container stop finishes the current run first.
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signal_number in (signal.SIGINT, signal.SIGTERM):
        # Not loop.add_signal_handler: it does not exist on Windows.
        signal.signal(signal_number, lambda *_: loop.call_soon_threadsafe(stop.set))

    async with AsyncOpenAI(api_key=key, timeout=60, max_retries=2) as client:
        engine = WorkflowEngine(
            lambda _: settings.openai_model, OpenAIProvider(openai_client=client)
        )
        logger.info("worker_started", extra={"model": settings.openai_model})
        sessions = sessionmaker(get_engine(), expire_on_commit=False)
        await run_forever(sessions, engine, stop, settings.workflow_daily_limit)
    logger.info("worker_stopped")


if __name__ == "__main__":
    asyncio.run(main())
