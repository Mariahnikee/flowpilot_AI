"""Whether a worker is running. Without one, nothing is processed or sent."""

from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.clock import database_now
from app.models import WorkerHeartbeat

HEARTBEAT_SECONDS = 20
OFFLINE_AFTER = timedelta(seconds=60)


@dataclass(frozen=True)
class WorkerStatus:
    is_online: bool
    email_backend: str | None
    ai_model: str | None


def get_worker_status(db: Session) -> WorkerStatus:
    recent = list(
        db.scalars(
            select(WorkerHeartbeat)
            .where(WorkerHeartbeat.last_seen_at > database_now(db) - OFFLINE_AFTER)
            .order_by(WorkerHeartbeat.last_seen_at.desc())
        )
    )
    if not recent:
        return WorkerStatus(is_online=False, email_backend=None, ai_model=None)
    return WorkerStatus(
        is_online=True,
        email_backend=recent[0].email_backend,
        ai_model=next((worker.ai_model for worker in recent if worker.ai_model), None),
    )


def record_heartbeat(
    db: Session, worker_id: UUID, *, email_backend: str, ai_model: str | None
) -> None:
    now = database_now(db)
    values = {"last_seen_at": now, "email_backend": email_backend, "ai_model": ai_model}
    db.execute(
        insert(WorkerHeartbeat)
        .values(id=worker_id, **values)
        .on_conflict_do_update(index_elements=[WorkerHeartbeat.id], set_=values)
    )
    # Rows left by workers that crashed.
    db.execute(
        delete(WorkerHeartbeat).where(WorkerHeartbeat.last_seen_at < now - timedelta(days=1))
    )
    db.commit()


def remove_heartbeat(db: Session, worker_id: UUID) -> None:
    db.execute(delete(WorkerHeartbeat).where(WorkerHeartbeat.id == worker_id))
    db.commit()
