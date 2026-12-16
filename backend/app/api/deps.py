from collections.abc import Callable
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, Query, Request

from app.core.errors import AppError
from app.db.session import SessionDep
from app.models import Role
from app.services.auth import AuthContext, resolve_session

SESSION_COOKIE = "flowpilot_session"
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=100_000)]
Search = Annotated[str | None, Query(max_length=100)]


def require_same_origin(request: Request) -> None:
    """CSRF protection, in addition to the SameSite cookie.

    Browsers always send Origin with a cross-site write, and a page cannot fake it.
    Clients that are not browsers send neither header and have no cookie to abuse.
    """
    if request.method in _SAFE_METHODS:
        return
    site = request.headers.get("sec-fetch-site", "none")
    origin = request.headers.get("origin")
    host_matches = origin is None or urlsplit(origin).netloc == request.headers.get("host")
    if site not in ("same-origin", "none") or not host_matches:
        raise AppError(403, "cross_origin_request", "This request came from another site.")


def current_auth(request: Request, db: SessionDep) -> AuthContext:
    token = request.cookies.get(SESSION_COOKIE)
    auth = resolve_session(db, token) if token else None
    if auth is None:
        raise AppError(401, "not_authenticated", "Please sign in.")
    return auth


AuthDep = Annotated[AuthContext, Depends(current_auth)]


def require_role(*allowed: Role) -> Callable[[AuthContext], AuthContext]:
    def check(auth: AuthDep) -> AuthContext:
        if auth.role not in allowed:
            raise AppError(403, "forbidden", "Your role does not allow this.")
        return auth

    return check


AdminDep = Annotated[AuthContext, Depends(require_role(Role.OWNER, Role.ADMIN))]
