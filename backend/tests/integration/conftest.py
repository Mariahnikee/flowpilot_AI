import os
from collections.abc import Iterator

import pytest
from alembic.config import Config
from dotenv import dotenv_values
from sqlalchemy import Engine, create_engine, make_url

from app.core.config import REPO_ROOT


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
def engine(database_url: str) -> Iterator[Engine]:
    test_engine = create_engine(database_url)
    yield test_engine
    test_engine.dispose()


@pytest.fixture
def alembic_config(database_url: str) -> Config:
    config = Config(REPO_ROOT / "backend" / "alembic.ini")
    config.attributes["database_url"] = database_url
    return config
