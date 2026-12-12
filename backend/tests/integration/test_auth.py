from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AuditEvent, AuthSession, LoginFailure, Membership, Role, User
from app.services.auth import MAX_FAILURES
from tests.integration.conftest import PASSWORD, NewClient

pytestmark = pytest.mark.integration
SignUp = Callable[[str], TestClient]


def log_in(client: TestClient, email: str, password: str = PASSWORD) -> int:
    body = {"email": email, "password": password}
    return client.post("/api/auth/login", json=body).status_code


def test_register_signs_in_the_owner_of_a_new_workspace(sign_up: SignUp) -> None:
    me = sign_up("Ada@Example.com").get("/api/auth/me").json()
    assert me["user"]["email"] == "ada@example.com"
    assert me["role"] == "owner"
    assert "password" not in str(me)


def test_session_cookie_is_protected(new_client: NewClient, sign_up: SignUp) -> None:
    sign_up("ada@example.com")
    response = new_client().post(
        "/api/auth/login", json={"email": "ada@example.com", "password": PASSWORD}
    )
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "samesite=lax" in cookie.lower()
    assert "Secure" not in cookie  # Local development uses plain HTTP.


def test_session_cookie_needs_https_in_production(
    new_client: NewClient, sign_up: SignUp, monkeypatch: pytest.MonkeyPatch
) -> None:
    sign_up("ada@example.com")
    monkeypatch.setattr(get_settings(), "app_env", "production")
    response = new_client().post(
        "/api/auth/login", json={"email": "ada@example.com", "password": PASSWORD}
    )
    assert "Secure" in response.headers["set-cookie"]


def test_password_and_session_token_are_not_stored(sign_up: SignUp, db: Session) -> None:
    client = sign_up("ada@example.com")
    assert db.scalars(select(User.password_hash)).one().startswith("$argon2id$")
    token = client.cookies["flowpilot_session"]
    assert db.scalars(select(AuthSession.token_hash)).one() != token


def test_email_can_only_register_once(sign_up: SignUp, new_client: NewClient) -> None:
    sign_up("ada@example.com")
    response = new_client().post(
        "/api/auth/register",
        json={
            "email": "ADA@example.com",
            "password": PASSWORD,
            "full_name": "Ada",
            "workspace_name": "Again",
        },
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"


@pytest.mark.parametrize(
    "change",
    [{"password": "short"}, {"email": "nope"}, {"full_name": "  "}, {"role": "admin"}],
)
def test_register_rejects_bad_input(new_client: NewClient, change: dict[str, str]) -> None:
    body = {
        "email": "ada@example.com",
        "password": PASSWORD,
        "full_name": "Ada",
        "workspace_name": "W",
    }
    response = new_client().post("/api/auth/register", json=body | change)
    assert response.status_code == 422


def test_wrong_password_and_unknown_email_look_the_same(
    sign_up: SignUp, new_client: NewClient
) -> None:
    sign_up("ada@example.com")
    errors = []
    for email in ("ada@example.com", "nobody@example.com"):
        response = new_client().post(
            "/api/auth/login", json={"email": email, "password": "wrong-password"}
        )
        assert response.status_code == 401
        errors.append((response.json()["error"]["code"], response.json()["error"]["message"]))
    assert errors[0] == errors[1]


def test_repeated_failures_are_blocked_then_allowed_again(
    sign_up: SignUp, new_client: NewClient, db: Session
) -> None:
    sign_up("ada@example.com")
    client = new_client()
    for _ in range(MAX_FAILURES):
        assert log_in(client, "ada@example.com", "wrong-password") == 401
    assert log_in(client, "ada@example.com") == 429  # Even with the right password.
    assert log_in(client, "someone.else@example.com", "x") == 401

    db.execute(update(LoginFailure).values(created_at=datetime.now(UTC) - timedelta(minutes=16)))
    db.commit()
    assert log_in(client, "ada@example.com") == 200


def test_logout_ends_the_session_on_the_server(sign_up: SignUp, new_client: NewClient) -> None:
    client = sign_up("ada@example.com")
    stolen = client.cookies["flowpilot_session"]
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401

    thief = new_client()
    thief.cookies.set("flowpilot_session", stolen)
    assert thief.get("/api/auth/me").status_code == 401


def test_expired_session_is_rejected(sign_up: SignUp, db: Session) -> None:
    client = sign_up("ada@example.com")
    db.execute(update(AuthSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()
    assert client.get("/api/auth/me").status_code == 401


def test_deactivated_user_loses_access(sign_up: SignUp, new_client: NewClient, db: Session) -> None:
    client = sign_up("ada@example.com")
    db.execute(update(User).values(is_active=False))
    db.commit()
    assert client.get("/api/auth/me").status_code == 401
    assert log_in(new_client(), "ada@example.com") == 401


def test_removed_member_loses_access(sign_up: SignUp, db: Session) -> None:
    client = sign_up("ada@example.com")
    db.execute(delete(Membership))
    db.commit()
    assert client.get("/api/auth/me").status_code == 401
    assert db.scalars(select(AuthSession)).all() == []


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.example"},
        {"Origin": "null"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
    ],
)
def test_writes_from_another_site_are_blocked(sign_up: SignUp, headers: dict[str, str]) -> None:
    client = sign_up("ada@example.com")
    response = client.post("/api/auth/logout", headers=headers)
    assert response.status_code == 403
    assert client.get("/api/auth/me").status_code == 200


def test_writes_from_our_own_site_are_allowed(sign_up: SignUp) -> None:
    headers = {"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"}
    response = sign_up("ada@example.com").post("/api/auth/logout", headers=headers)
    assert response.status_code == 204


@pytest.mark.parametrize(
    ("role", "expected"), [(Role.OWNER, 200), (Role.ADMIN, 200), (Role.MEMBER, 403)]
)
def test_only_owners_and_admins_change_the_workspace(
    sign_up: SignUp, db: Session, role: Role, expected: int
) -> None:
    client = sign_up("ada@example.com")
    db.execute(update(Membership).values(role=role))  # Applies without signing in again.
    db.commit()
    response = client.patch("/api/workspace", json={"business_instructions": "Be brief."})
    assert response.status_code == expected

    saved = client.get("/api/workspace").json()["business_instructions"]
    assert saved == ("Be brief." if expected == 200 else "")
    updates = db.scalars(select(AuditEvent).where(AuditEvent.action == "workspace.updated")).all()
    assert len(updates) == (1 if expected == 200 else 0)
    if updates:
        assert updates[0].actor_name == "Test Person"
        assert updates[0].data == {"fields": ["business_instructions"]}
