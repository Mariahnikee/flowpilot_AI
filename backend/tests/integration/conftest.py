import os
from collections.abc import Callable, Iterator

import pytest
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, create_engine, make_url, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import REPO_ROOT
from app.db.session import get_session
from app.models import Base

PASSWORD = "correct-horse-battery"
NewClient = Callable[[], TestClient]


@pytest.fixture(scope="session")
def database_url() -> str:
    """Missing configuration fails the run: a skip would look like a pass."""
    url = os.environ.get("TEST_DATABASE_URL") or dotenv_values(REPO_ROOT / ".env").get(
        "TEST_DATABASE_URL"
    )
    if not url:
        pytest.fail("Set TEST_DATABASE_URL, or run only tests/unit.")
    if not (make_url(url).database or "").endswith("_test"):
        pytest.fail("TEST_DATABASE_URL must name a database ending in _test.")
    return url


@pytest.fixture(scope="session")
def alembic_config(database_url: str) -> Config:
    config = Config(REPO_ROOT / "backend" / "alembic.ini")
    config.attributes["database_url"] = database_url
    return config


@pytest.fixture(scope="session")
def engine(database_url: str, alembic_config: Config) -> Iterator[Engine]:
    command.upgrade(alembic_config, "head")
    test_engine = create_engine(database_url)
    # `python -m evals.run` leaves its enquiries here so they can be inspected. The tests
    # themselves never save anything, and some expect to start without data.
    with test_engine.begin() as conn:
        tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
        conn.execute(text(f"TRUNCATE {tables} CASCADE"))
    yield test_engine
    test_engine.dispose()


@pytest.fixture
def connection(engine: Engine) -> Iterator[Connection]:
    """Each test runs in one outer transaction that is always rolled back."""
    with engine.connect() as conn:
        transaction = conn.begin()
        yield conn
        transaction.rollback()


@pytest.fixture
def db(connection: Connection) -> Iterator[Session]:
    with Session(connection, join_transaction_mode="create_savepoint") as session:
        yield session


@pytest.fixture
def sessions(connection: Connection) -> sessionmaker[Session]:
    return sessionmaker(
        connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    )


@pytest.fixture
def new_client(app: FastAPI, connection: Connection) -> NewClient:
    """Makes a separate browser: its own cookies, the same test database."""

    def session() -> Iterator[Session]:
        with Session(
            connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        ) as request_db:
            yield request_db

    app.dependency_overrides[get_session] = session
    return lambda: TestClient(app)


@pytest.fixture
def sign_up(new_client: NewClient) -> Callable[[str], TestClient]:
    """Registers an owner with their own workspace, and returns their signed-in client."""

    def register(email: str) -> TestClient:
        client = new_client()
        response = client.post(
            "/api/auth/register",
            json={
                "email": email,
                "password": PASSWORD,
                "full_name": "Test Person",
                "workspace_name": f"Workspace of {email}",
            },
        )
        assert response.status_code == 201, response.text
        return client

    return register
