import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.errors import AppError
from app.main import create_app


def test_live_does_not_need_the_database(client: TestClient) -> None:
    response = client.get("/api/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_reports_an_unreachable_database(client: TestClient) -> None:
    response = client.get("/api/health/ready")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "database_unavailable"
    assert "127.0.0.1" not in response.text


def test_unknown_route_uses_the_error_shape(client: TestClient) -> None:
    response = client.get("/api/nope")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_crash_returns_a_safe_500(app: FastAPI, client: TestClient) -> None:
    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail")

    response = client.get("/boom")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert response.json()["error"]["request_id"] == response.headers["X-Request-ID"]
    assert "secret" not in response.text


def test_app_error_keeps_its_status_and_code(app: FastAPI, client: TestClient) -> None:
    @app.get("/conflict")
    def conflict() -> None:
        raise AppError(409, "already_done", "That was already done.")

    response = client.get("/conflict")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "already_done"


class Credentials(BaseModel):
    password: int


def test_validation_error_names_the_field_without_echoing_input(
    app: FastAPI, client: TestClient
) -> None:
    @app.post("/login")
    def login(body: Credentials) -> None: ...

    response = client.post("/login", json={"password": "hunter2"})
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "body.password"
    assert "hunter2" not in response.text


def test_valid_request_id_is_kept(client: TestClient) -> None:
    response = client.get("/api/health/live", headers={"X-Request-ID": "trace-12345"})
    assert response.headers["X-Request-ID"] == "trace-12345"


@pytest.mark.parametrize("supplied", ["short", "x" * 65, 'has "quotes" in it'])
def test_unsafe_request_id_is_replaced(client: TestClient, supplied: str) -> None:
    response = client.get("/api/health/live", headers={"X-Request-ID": supplied})
    assert response.headers["X-Request-ID"] != supplied


def test_docs_are_not_published_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("EMAIL_BACKEND", "file")
    get_settings.cache_clear()
    try:
        production = TestClient(create_app())
        assert production.get("/api/docs").status_code == 404
        assert production.get("/api/openapi.json").status_code == 404
    finally:
        get_settings.cache_clear()


def test_docs_describe_the_error_shape_the_api_returns(client: TestClient) -> None:
    schema = client.get("/api/openapi.json").json()
    assert "HTTPValidationError" not in schema["components"]["schemas"]
    responses = schema["paths"]["/api/auth/login"]["post"]["responses"]
    shape = responses["4XX"]["content"]["application/json"]["schema"]["$ref"]
    assert shape.endswith("/ErrorResponse")
