from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session


def database_now(db: Session) -> datetime:
    """The database's clock. Workers on other machines may disagree about the time, and a
    worker running slow would not see new work, or would take over a job too early."""
    # Reading the time must not save changes the caller is still making.
    with db.no_autoflush:
        now: datetime = db.execute(select(func.clock_timestamp())).scalar_one()
    return now
