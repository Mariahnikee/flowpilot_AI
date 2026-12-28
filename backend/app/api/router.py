from fastapi import APIRouter, Depends

from app.api.deps import require_same_origin
from app.api.routes import (
    activity,
    audit,
    auth,
    crm,
    enquiries,
    health,
    overview,
    proposals,
    workspace,
)
from app.core.errors import ErrorResponse

api_router = APIRouter(
    prefix="/api",
    dependencies=[Depends(require_same_origin)],
    # Replaces FastAPI's own validation error in the docs, which this API never returns.
    responses={"4XX": {"model": ErrorResponse, "description": "Refused; see `error.code`"}},
)
for module in (health, auth, workspace, overview, enquiries, crm, proposals, activity, audit):
    api_router.include_router(module.router)
