from typing import Any

from sqlalchemy import Row, Select, func, select
from sqlalchemy.orm import Session


def fetch_page(
    db: Session, query: Select[*tuple[Any, ...]], *order: Any, limit: int, offset: int
) -> tuple[list[Row[*tuple[Any, ...]]], int]:
    """Returns (one page of rows, how many there are in total)."""
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    rows = db.execute(query.order_by(*order).limit(limit).offset(offset))
    return list(rows), total
