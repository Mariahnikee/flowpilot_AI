"""Keeps docs/api.md in step with the real routes and who may use them."""

import re

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import REPO_ROOT

ROW = re.compile(r"^\| `([A-Z]+) (/api/\S+)` \| (Public|Any|Admin) \|", re.MULTILINE)


def documented() -> list[tuple[str, str, str]]:
    return ROW.findall((REPO_ROOT / "docs" / "api.md").read_text(encoding="utf-8"))


def test_every_route_is_documented_once(app: FastAPI) -> None:
    actual = sorted(
        (method.upper(), path)
        for path, methods in app.openapi()["paths"].items()
        for method in methods
    )
    assert sorted((method, path) for method, path, _ in documented()) == actual


def test_routes_not_marked_public_need_sign_in(client: TestClient) -> None:
    for method, path, who in documented():
        if who == "Public":
            continue
        url = re.sub(r"\{\w+\}", "00000000-0000-0000-0000-000000000000", path)
        assert client.request(method, url).status_code == 401, f"{method} {path}"
