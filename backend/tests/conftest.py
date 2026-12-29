import itertools
import os
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from argon2 import PasswordHasher
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import make_url

from breachgrid.demo import load_sample_office
from breachgrid.identity.rules import Role
from breachgrid.identity.service import Identity
from breachgrid.main import create_app, open_database
from breachgrid.platform.database import Database
from breachgrid.platform.settings import Settings

FAST_HASHER = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)


# Set to a PostgreSQL server where databases may be created, to run every test on PostgreSQL instead of SQLite.
POSTGRESQL = os.environ.get("TEST_POSTGRESQL_URL", "")


def pytest_collection_modifyitems(items) -> None:
    for item in items:
        if POSTGRESQL and item.get_closest_marker("sqlite_only"):
            item.add_marker(pytest.mark.skip(reason="looks inside the SQLite file"))


@pytest.fixture(scope="session")
def template() -> Iterator[str]:
    """A migrated PostgreSQL database that each test copies."""
    if not POSTGRESQL:
        yield ""
        return
    name = "breachgrid_test_template"
    with psycopg.connect(POSTGRESQL, autocommit=True) as server:
        server.execute(f"DROP DATABASE IF EXISTS {name}")
        server.execute(f"CREATE DATABASE {name}")
    database = Database(Path(), make_url(POSTGRESQL).set(database=name).render_as_string(False))
    database.migrate()
    database.close()
    yield name
    with psycopg.connect(POSTGRESQL, autocommit=True) as server:
        server.execute(f"DROP DATABASE {name}")


@pytest.fixture
def database_url(template: str) -> Iterator[str]:
    if not template:
        yield ""
        return
    name = f"breachgrid_test_{uuid4().hex}"
    with psycopg.connect(POSTGRESQL, autocommit=True) as server:
        server.execute(f"CREATE DATABASE {name} TEMPLATE {template}")
        yield make_url(POSTGRESQL).set(database=name).render_as_string(False)
        server.execute(f"DROP DATABASE {name} WITH (FORCE)")


@pytest.fixture
def settings(tmp_path: Path, database_url: str) -> Settings:
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<!doctype html><title>BreachGrid</title>")
    return Settings(
        data_dir=tmp_path / "data", database_url=database_url, web_dir=web, allowed_hosts=["testserver"]
    )


@pytest.fixture
def database(settings: Settings) -> Iterator[Database]:
    database = open_database(settings)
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
