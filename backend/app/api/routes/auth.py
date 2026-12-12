from fastapi import APIRouter, Request, Response

from app.api.deps import SESSION_COOKIE, AuthDep
from app.core.config import get_settings
from app.db.session import SessionDep
from app.schemas.auth import LoginRequest, MeResponse, RegisterRequest
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(auth_service.SESSION_LIFETIME.total_seconds()),
        httponly=True,  # JavaScript, including injected script, cannot read it.
        samesite="lax",
        secure=get_settings().app_env == "production",
    )


@router.post("/register", status_code=201)
def register(body: RegisterRequest, response: Response, db: SessionDep) -> MeResponse:
    """Creates a user and a new workspace they own, and signs them in."""
    auth, token = auth_service.register(db, **body.model_dump())
    _set_session_cookie(response, token)
    return MeResponse.model_validate(auth)


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response, db: SessionDep) -> MeResponse:
    ip = request.client.host if request.client else "unknown"
    auth, token = auth_service.log_in(db, email=body.email, password=body.password, ip=ip)
    _set_session_cookie(response, token)
    return MeResponse.model_validate(auth)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: SessionDep) -> None:
    """Works with an expired session too, so signing out never fails."""
    if token := request.cookies.get(SESSION_COOKIE):
        auth_service.log_out(db, token)
    response.delete_cookie(SESSION_COOKIE)


@router.get("/me")
def me(auth: AuthDep) -> MeResponse:
    return MeResponse.model_validate(auth)
