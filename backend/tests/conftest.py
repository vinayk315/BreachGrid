import itertools
from collections.abc import Iterator
from pathlib import Path

import pytest
from argon2 import PasswordHasher
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sentinel.demo import load_sample_office
from sentinel.identity.rules import Role
from sentinel.identity.service import Identity
from sentinel.main import create_app
from sentinel.platform.database import Database
from sentinel.platform.settings import Settings

FAST_HASHER = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<!doctype html><title>SENTINEL-X</title>")
    return Settings(data_dir=tmp_path / "data", web_dir=web, allowed_hosts=["testserver"])


@pytest.fixture
def database(settings: Settings) -> Iterator[Database]:
    database = Database(settings.database_path)
    database.migrate()
    yield database
    database.close()


@pytest.fixture
def identity(database: Database) -> Identity:
    return Identity(database, FAST_HASHER)


@pytest.fixture
def app(settings: Settings, identity: Identity) -> FastAPI:
    return create_app(settings, identity)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, base_url="https://testserver", raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def passwords(identity: Identity) -> dict[Role, str]:
    chosen = {role: f"correct horse {number} staple" for number, role in enumerate(Role)}
    for role, password in chosen.items():
        identity.add_user(f"{role}@example.com", role.title(), role, password)
    return chosen


@pytest.fixture
def sign_in(client: TestClient, passwords: dict[Role, str]):
    """Signs a role in and returns its CSRF token."""

    def _sign_in(role: Role = Role.ANALYST) -> str:
        response = client.post(
            "/api/v1/session", json={"email": f"{role}@example.com", "password": passwords[role]}
        )
        assert response.status_code == 200, response.text
        return response.json()["csrf_token"]

    return _sign_in


@pytest.fixture
def office(database: Database) -> None:
    with database.write() as connection:
        load_sample_office(connection)


@pytest.fixture
def source_key(app: FastAPI) -> str:
    return app.state.alerts.add_source("Test source")[1]


@pytest.fixture
def send(client: TestClient, source_key: str):
    """Sends one alert. Each call is a new delivery unless external_id says otherwise."""
    numbers = itertools.count()

    def _send(key: str | None = None, **fields):
        body = {
            "external_id": f"delivery-{next(numbers)}",
            "host": "srv-files-01",
            "rule": "login-guessing",
            "title": "Repeated failed logins",
            "severity": "medium",
            "occurred_at": "2026-01-02T03:04:05Z",
            **fields,
        }
        headers = {"Authorization": f"Bearer {source_key if key is None else key}"}
        return client.post("/api/v1/ingest/alerts", json=body, headers=headers)

    return _send
