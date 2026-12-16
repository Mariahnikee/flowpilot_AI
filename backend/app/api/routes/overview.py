from fastapi import APIRouter

from app.api.deps import AuthDep
from app.db.session import SessionDep
from app.schemas.overview import OverviewOut, WorkerStatusOut
from app.services import overview, system

router = APIRouter(tags=["overview"])


@router.get("/overview")
def get_overview(auth: AuthDep, db: SessionDep) -> OverviewOut:
    return OverviewOut.model_validate(overview.get_overview(db, auth.workspace.id))


@router.get("/worker-status")
def get_worker_status(_: AuthDep, db: SessionDep) -> WorkerStatusOut:
    """Reported by the worker itself, so it describes what is really running."""
    return WorkerStatusOut.model_validate(system.get_worker_status(db))
