from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.seed import ENQUIRIES, PEOPLE, seed
from app.models import AuditEvent, Enquiry, User
from tests.integration.conftest import PASSWORD, NewClient

pytestmark = pytest.mark.integration
SignUp = Callable[[str], TestClient]

ENQUIRY = {
    "channel": "email",
    "subject": "New kitchen",
    "body": "How does it work?",
    "customer_email": "Dan@Example.com",
}


def test_create_then_read_an_enquiry(sign_up: SignUp, db: Session) -> None:
    client = sign_up("ada@example.com")
    created = client.post("/api/enquiries", json=ENQUIRY)
    assert created.status_code == 201
    body = created.json()
    assert body["status"] == "received"
    assert body["customer_email"] == "dan@example.com"
    assert body["category"] is None  # Nothing has classified it, and the API says so.
    assert client.get(f"/api/enquiries/{body['id']}").json() == body
    actions = db.scalars(select(AuditEvent.action)).all()
    assert actions.count("enquiry.created") == 1


def test_list_is_newest_first_with_paging_and_a_filter(sign_up: SignUp) -> None:
    client = sign_up("ada@example.com")
    for number in range(3):
        client.post("/api/enquiries", json=ENQUIRY | {"subject": f"Enquiry {number}"})

    page = client.get("/api/enquiries", params={"limit": 2}).json()
    assert page["total"] == 3
    assert [item["subject"] for item in page["items"]] == ["Enquiry 2", "Enquiry 1"]
    rest = client.get("/api/enquiries", params={"limit": 2, "offset": 2}).json()
    assert [item["subject"] for item in rest["items"]] == ["Enquiry 0"]
    assert client.get("/api/enquiries", params={"status": "failed"}).json()["total"] == 0


def test_another_workspaces_enquiries_are_invisible(sign_up: SignUp) -> None:
    ada, eve = sign_up("ada@example.com"), sign_up("eve@example.com")
    enquiry_id = ada.post("/api/enquiries", json=ENQUIRY).json()["id"]

    assert eve.get(f"/api/enquiries/{enquiry_id}").status_code == 404
    assert eve.get("/api/enquiries").json() == {"items": [], "total": 0}
    members = eve.get("/api/workspace/members").json()
    assert [member["email"] for member in members] == ["eve@example.com"]


def test_caller_cannot_choose_the_workspace(sign_up: SignUp) -> None:
    ada, eve = sign_up("ada@example.com"), sign_up("eve@example.com")
    target = ada.get("/api/workspace").json()["id"]
    assert eve.post("/api/enquiries", json=ENQUIRY | {"workspace_id": target}).status_code == 422


@pytest.mark.parametrize(
    "change",
    [
        {"body": "   "},
        {"body": "x" * 10_001},
        {"body": "nul\x00byte"},
        {"customer_phone": "call me"},
        {"channel": "fax"},
    ],
)
def test_bad_input_is_rejected(sign_up: SignUp, change: dict[str, str]) -> None:
    client = sign_up("ada@example.com")
    assert client.post("/api/enquiries", json=ENQUIRY | change).status_code == 422


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/auth/me"),
        ("GET", "/api/workspace"),
        ("PATCH", "/api/workspace"),
        ("GET", "/api/workspace/members"),
        ("GET", "/api/enquiries"),
        ("POST", "/api/enquiries"),
        ("GET", "/api/enquiries/00000000-0000-0000-0000-000000000000"),
    ],
)
def test_signing_in_is_required(new_client: NewClient, method: str, path: str) -> None:
    client = new_client()
    client.cookies.set("flowpilot_session", "made-up-token")
    response = client.request(method, path, json={} if method != "GET" else None)
    assert response.status_code == 401


def test_seed_is_repeatable_and_invents_no_ai_results(db: Session, new_client: NewClient) -> None:
    assert seed(db, PASSWORD) is True
    assert seed(db, PASSWORD) is False
    assert len(db.scalars(select(User)).all()) == len(PEOPLE)
    enquiries = db.scalars(select(Enquiry)).all()
    assert len(enquiries) == len(ENQUIRIES)
    assert all(e.category is None and e.priority is None for e in enquiries)

    client = new_client()
    client.post("/api/auth/login", json={"email": PEOPLE[2][0], "password": PASSWORD})
    assert client.get("/api/auth/me").json()["role"] == "member"
