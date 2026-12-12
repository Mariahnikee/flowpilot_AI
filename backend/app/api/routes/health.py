import logging
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import AppError, ErrorResponse
from app.db.session import SessionDep

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/health", tags=["health"])


class LiveResponse(BaseModel):
    status: Literal["ok"] = "ok"


class ReadyResponse(BaseModel):
    status: Literal["ok"] = "ok"
    database: Literal["ok"] = "ok"


@router.get("/live", summary="Is the process running?")
def live() -> LiveResponse:
    return LiveResponse()


@router.get(
    "/ready",
    summary="Can the API serve requests?",
    responses={503: {"model": ErrorResponse, "description": "The database is unreachable"}},
)
def ready(session: SessionDep) -> ReadyResponse:
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.warning("database_unreachable", extra={"error_type": type(exc).__name__})
        raise AppError(503, "database_unavailable", "The database is unreachable.") from exc
    return ReadyResponse()
