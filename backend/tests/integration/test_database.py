from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, inspect
from sqlalchemy.orm import Session

from app.db.session import get_session

pytestmark = pytest.mark.integration


def test_ready_when_the_database_is_up(app: FastAPI, client: TestClient, engine: Engine) -> None:
    def session() -> Iterator[Session]:
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_session] = session
    response = client.get("/api/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_migrations_apply_and_match_the_models(alembic_config: Config, engine: Engine) -> None:
    command.upgrade(alembic_config, "head")
    assert "alembic_version" in inspect(engine).get_table_names()
    command.check(alembic_config)  # Raises if a model change has no migration.
