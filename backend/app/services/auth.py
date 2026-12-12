from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import hash_password, hash_token, new_session_token, verify_password
from app.models import AuthSession, LoginFailure, Membership, Role, User, Workspace
from app.services.audit import record_user_action

SESSION_LIFETIME = timedelta(days=7)
FAILURE_WINDOW = timedelta(minutes=15)
MAX_FAILURES = 5


@dataclass(frozen=True)
class AuthContext:
    """Who is calling, and in which workspace. Always built from the session, not from input."""

    user: User
    workspace: Workspace
    role: Role


def register(
    db: Session, *, email: str, password: str, full_name: str, workspace_name: str
) -> tuple[AuthContext, str]:
    user = User(email=email, full_name=full_name, password_hash=hash_password(password))
    workspace = Workspace(name=workspace_name)
    db.add_all([user, workspace])
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "email_taken", "An account with this email already exists.") from exc
    db.add(Membership(user_id=user.id, workspace_id=workspace.id, role=Role.OWNER))
    record_user_action(
        db,
        workspace_id=workspace.id,
        user=user,
        action="workspace.created",
        entity_type="workspace",
        entity_id=workspace.id,
    )
    db.flush()
    token = _start_session(db, user, workspace)
    db.commit()
    return AuthContext(user, workspace, Role.OWNER), token


def log_in(db: Session, *, email: str, password: str, ip: str) -> tuple[AuthContext, str]:
    now = datetime.now(UTC)
    same_caller = (LoginFailure.email == email, LoginFailure.ip == ip)
    failures = db.scalar(
        select(func.count())
        .select_from(LoginFailure)
        .where(*same_caller, LoginFailure.created_at > now - FAILURE_WINDOW)
    )
    if (failures or 0) >= MAX_FAILURES:
        raise AppError(
            429, "too_many_attempts", "Too many failed attempts. Try again in 15 minutes."
        )

    row = db.execute(
        select(User, Workspace, Membership.role)
        .join(Membership, Membership.user_id == User.id)
        .join(Workspace, Workspace.id == Membership.workspace_id)
        .where(User.email == email, User.is_active)
        .order_by(Membership.created_at)
        .limit(1)
    ).one_or_none()
    if not verify_password(password, row[0].password_hash if row else None) or row is None:
        db.add(LoginFailure(email=email, ip=ip, created_at=now))
        db.commit()
        raise AppError(401, "invalid_credentials", "The email or password is incorrect.")

    user, workspace, role = row
    db.execute(delete(LoginFailure).where(*same_caller))
    db.execute(delete(LoginFailure).where(LoginFailure.created_at <= now - FAILURE_WINDOW))
    db.execute(delete(AuthSession).where(AuthSession.expires_at <= now))
    token = _start_session(db, user, workspace)
    db.commit()
    return AuthContext(user, workspace, role), token


def resolve_session(db: Session, token: str) -> AuthContext | None:
    """Reads the role on every request, so a role change or removal applies immediately."""
    row = db.execute(
        select(User, Workspace, Membership.role)
        .select_from(AuthSession)
        .join(User, User.id == AuthSession.user_id)
        .join(Workspace, Workspace.id == AuthSession.workspace_id)
        .join(
            Membership,
            (Membership.user_id == AuthSession.user_id)
            & (Membership.workspace_id == AuthSession.workspace_id),
        )
        .where(
            AuthSession.token_hash == hash_token(token),
            AuthSession.expires_at > datetime.now(UTC),
            User.is_active,
        )
    ).one_or_none()
    return AuthContext(*row) if row else None


def log_out(db: Session, token: str) -> None:
    db.execute(delete(AuthSession).where(AuthSession.token_hash == hash_token(token)))
    db.commit()


def _start_session(db: Session, user: User, workspace: Workspace) -> str:
    token = new_session_token()
    db.add(
        AuthSession(
            token_hash=hash_token(token),
            user_id=user.id,
            workspace_id=workspace.id,
            expires_at=datetime.now(UTC) + SESSION_LIFETIME,
        )
    )
    return token
