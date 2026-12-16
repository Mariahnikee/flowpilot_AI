"""Inviting people, joining, and who may change whose access."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import Invitation

pytestmark = pytest.mark.integration

PASSWORD = "correct-horse-battery"
SignUp = Callable[[str], TestClient]
NewClient = Callable[[], TestClient]


@pytest.fixture
def join(new_client: NewClient) -> Callable[..., TestClient]:
    """Invites someone and signs them up through the link."""

    def run(inviter: TestClient, email: str, role: str) -> TestClient:
        token = inviter.post(
            "/api/workspace/invitations", json={"email": email, "role": role}
        ).json()["token"]
        client = new_client()
        response = client.post(
            "/api/auth/accept-invitation",
            json={"token": token, "full_name": email, "password": PASSWORD},
        )
        assert response.status_code == 201, response.text
        return client

    return run


def user_id(client: TestClient) -> Any:
    return client.get("/api/auth/me").json()["user"]["id"]


def test_invited_person_joins_with_the_given_role_once(
    sign_up: SignUp, new_client: NewClient
) -> None:
    owner = sign_up("ada@example.com")
    invitation = owner.post(
        "/api/workspace/invitations", json={"email": "Bo@Example.com", "role": "member"}
    ).json()
    assert "token" not in owner.get("/api/workspace/invitations").json()[0]

    guest = new_client()
    details = guest.post("/api/auth/invitation", json={"token": invitation["token"]}).json()
    assert details == {
        "email": "bo@example.com",
        "workspace_name": "Workspace of ada@example.com",
    }
    body = {"token": invitation["token"], "full_name": "Bo", "password": PASSWORD}
    joined = guest.post("/api/auth/accept-invitation", json=body)
    assert (joined.status_code, joined.json()["role"]) == (201, "member")
    assert guest.get("/api/workspace").json()["name"] == "Workspace of ada@example.com"

    assert new_client().post("/api/auth/accept-invitation", json=body).status_code == 404
    assert owner.get("/api/workspace/invitations").json() == []
    assert len(owner.get("/api/workspace/members").json()) == 2


def test_expired_cancelled_and_replaced_links_do_not_work(
    sign_up: SignUp, new_client: NewClient, db: Session
) -> None:
    owner, guest = sign_up("ada@example.com"), new_client()

    def invite() -> Any:
        return owner.post("/api/workspace/invitations", json={"email": "bo@example.com"}).json()

    def works(invitation: Any) -> bool:
        response = guest.post("/api/auth/invitation", json={"token": invitation["token"]})
        return response.status_code == 200

    first, second = invite(), invite()
    assert (works(first), works(second)) == (False, True)
    assert owner.delete(f"/api/workspace/invitations/{second['id']}").status_code == 204
    assert not works(second)
    third = invite()
    db.execute(update(Invitation).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()
    assert not works(third)


def test_existing_account_cannot_be_invited(sign_up: SignUp) -> None:
    owner = sign_up("ada@example.com")
    sign_up("eve@example.com")
    response = owner.post("/api/workspace/invitations", json={"email": "eve@example.com"})
    assert (response.status_code, response.json()["error"]["code"]) == (409, "email_taken")


def test_roles_limit_who_manages_whom(sign_up: SignUp, join: Callable[..., TestClient]) -> None:
    owner = sign_up("ada@example.com")
    admin = join(owner, "admin@example.com", "admin")
    member = join(admin, "member@example.com", "member")
    owner_id, admin_id, member_id = user_id(owner), user_id(admin), user_id(member)

    def change(client: TestClient, target: Any, **body: Any) -> int:
        return client.patch(f"/api/workspace/members/{target}", json=body).status_code

    assert change(member, admin_id, is_active=False) == 403
    assert member.post("/api/workspace/invitations", json={"email": "x@e.com"}).status_code == 403
    assert member.get("/api/workspace/invitations").status_code == 403
    assert change(admin, owner_id, role="member") == 403
    assert change(admin, admin_id, role="owner") == 403
    assert change(admin, member_id, role="admin") == 403  # Admins cannot create admins.
    assert change(owner, member_id, role="owner") == 403
    assert change(owner, owner_id, is_active=False) == 403
    invite_admin = {"email": "x@example.com", "role": "admin"}
    assert admin.post("/api/workspace/invitations", json=invite_admin).status_code == 403
    assert change(sign_up("eve@example.com"), member_id, is_active=False) == 404
    assert change(owner, member_id, role="admin") == 200
    assert member.get("/api/auth/me").json()["role"] == "admin"


def test_turning_access_off_signs_the_person_out(
    sign_up: SignUp, join: Callable[..., TestClient]
) -> None:
    owner = sign_up("ada@example.com")
    member = join(owner, "bo@example.com", "member")
    url = f"/api/workspace/members/{user_id(member)}"
    login = {"email": "bo@example.com", "password": PASSWORD}

    assert owner.patch(url, json={"is_active": False}).json()["is_active"] is False
    assert member.get("/api/auth/me").status_code == 401
    assert member.post("/api/auth/login", json=login).status_code == 401
    owner.patch(url, json={"is_active": True})
    assert member.get("/api/auth/me").status_code == 401  # The old session stays ended.
    assert member.post("/api/auth/login", json=login).status_code == 200
