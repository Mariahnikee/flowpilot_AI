import os
from collections.abc import Iterator

# Set before the app is imported, so tests never use the development database by
# accident. Nothing listens on port 1, which also stands in for "database is down".
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "postgresql+psycopg://nobody:unused@127.0.0.1:1/unused"

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def app() -> FastAPI:
    return create_app()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
