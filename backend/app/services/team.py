"""Inviting people and managing their access.

Owners manage admins and members. Admins manage members only. Nobody manages an owner or
themselves, so a workspace cannot lose its last owner by accident.
"""

from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import hash_password, hash_token, new_session_token
from app.db.clock import database_now
from app.models import AuthSession, Invitation, Membership, Role, User, Workspace
from app.services.audit import record_user_action
from app.services.auth import AuthContext, start_session

INVITATION_LIFETIME = timedelta(days=7)


def invite(db: Session, auth: AuthContext, *, email: str, role: Role) -> tuple[Invitation, str]:
    """Returns (invitation, token). Inviting the same address again replaces the old link."""
    _require_may_manage(auth, role)
    if db.scalar(select(User.id).where(User.email == email)):
        raise AppError(409, "email_taken", "This person already has a FlowPilot account.")
    db.execute(
        delete(Invitation).where(
            Invitation.workspace_id == auth.workspace.id, Invitation.email == email
        )
    )
    token = new_session_token()
    invitation = Invitation(
        workspace_id=auth.workspace.id,
        email=email,
        role=role,
        token_hash=hash_token(token),
        invited_by_id=auth.user.id,
        expires_at=database_now(db) + INVITATION_LIFETIME,
    )
    db.add(invitation)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "already_invited", "This person was just invited. Try again.") from exc
    _record(db, auth, "member.invited", invitation.id, {"email": email, "role": role})
    db.commit()
    return invitation, token


def list_invitations(db: Session, auth: AuthContext) -> list[Invitation]:
    return list(
        db.scalars(
            select(Invitation)
            .where(
                Invitation.workspace_id == auth.workspace.id,
                Invitation.expires_at > database_now(db),
            )
            .order_by(Invitation.created_at)
        )
    )


def cancel_invitation(db: Session, auth: AuthContext, invitation_id: UUID) -> None:
    invitation = db.scalar(
        select(Invitation).where(
            Invitation.id == invitation_id, Invitation.workspace_id == auth.workspace.id
        )
    )
    if invitation is None:
        raise AppError(404, "invitation_not_found", "This invitation does not exist.")
    _require_may_manage(auth, invitation.role)
    _record(db, auth, "member.invitation_cancelled", invitation.id, {"email": invitation.email})
    db.delete(invitation)
    db.commit()


def find_invitation(db: Session, token: str, *, lock: bool = False) -> tuple[Invitation, Workspace]:
    query = (
        select(Invitation, Workspace)
        .join(Workspace, Workspace.id == Invitation.workspace_id)
        .where(Invitation.token_hash == hash_token(token), Invitation.expires_at > database_now(db))
    )
    row = db.execute(query.with_for_update(of=Invitation) if lock else query).one_or_none()
    if row is None:
        raise AppError(
            404, "invitation_invalid", "This invitation has expired or was already used."
        )
    invitation, workspace = row
    return invitation, workspace


def accept_invitation(
    db: Session, *, token: str, full_name: str, password: str
) -> tuple[AuthContext, str]:
    password_hash = hash_password(password)  # Slow on purpose, so do it before locking.
    invitation, workspace = find_invitation(db, token, lock=True)
    user = User(email=invitation.email, full_name=full_name, password_hash=password_hash)
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "email_taken", "An account with this email already exists.") from exc
    auth = AuthContext(user, workspace, invitation.role)
    db.add(Membership(user_id=user.id, workspace_id=workspace.id, role=invitation.role))
    db.delete(invitation)
    _record(db, auth, "member.joined", user.id, {"role": invitation.role})
    db.flush()
    session_token = start_session(db, user, workspace)
    db.commit()
    return auth, session_token


def update_member(
    db: Session, auth: AuthContext, user_id: UUID, *, role: Role | None, is_active: bool | None
) -> tuple[User, Role]:
    row = db.execute(
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.user_id == user_id, Membership.workspace_id == auth.workspace.id)
        .with_for_update()
    ).one_or_none()
    if row is None:
        raise AppError(404, "member_not_found", "This person is not in your workspace.")
    membership, user = row
    if user.id == auth.user.id:
        raise AppError(403, "forbidden", "You cannot change your own access.")
    _require_may_manage(auth, membership.role)
    if role is not None and role is not membership.role:
        _require_may_manage(auth, role)
        _record(db, auth, "member.role_changed", user.id, {"from": membership.role, "to": role})
        membership.role = role
    if is_active is not None and is_active is not user.is_active:
        user.is_active = is_active
        if not is_active:
            db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
        action = "member.reactivated" if is_active else "member.deactivated"
        _record(db, auth, action, user.id, {})
    db.commit()
    return user, membership.role


def _require_may_manage(auth: AuthContext, role: Role) -> None:
    manageable = {Role.OWNER: {Role.ADMIN, Role.MEMBER}, Role.ADMIN: {Role.MEMBER}}
    if role not in manageable.get(auth.role, set()):
        raise AppError(403, "forbidden", "Your role does not allow this.")


def _record(
    db: Session, auth: AuthContext, action: str, entity_id: UUID, data: dict[str, Any]
) -> None:
    record_user_action(
        db,
        workspace_id=auth.workspace.id,
        user=auth.user,
        action=action,
        entity_type="member",
        entity_id=entity_id,
        data=data,
    )
