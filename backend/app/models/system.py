from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.common import Timestamp, UuidPk


class WorkerHeartbeat(Base):
    """One row per running worker, so the app can say when nothing is being processed."""

    __tablename__ = "worker_heartbeats"

    id: Mapped[UuidPk]
    last_seen_at: Mapped[Timestamp]
    email_backend: Mapped[str] = mapped_column(String(40))
    ai_model: Mapped[str | None] = mapped_column(String(80))  # NULL: no key, agents are off.
