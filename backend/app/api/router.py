from fastapi import APIRouter, Depends

from app.api.deps import require_same_origin
from app.api.routes import auth, enquiries, health, workspace

api_router = APIRouter(prefix="/api", dependencies=[Depends(require_same_origin)])
for module in (health, auth, workspace, enquiries):
    api_router.include_router(module.router)
