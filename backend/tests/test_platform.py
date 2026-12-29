import json
import logging
import re
import sqlite3
from uuid import UUID

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError

from breachgrid.identity.access import public
from breachgrid.main import create_app
from breachgrid.platform.clock import new_id
from breachgrid.platform.database import MIGRATIONS, Database
from breachgrid.platform.limits import AttemptLimiter
from breachgrid.platform.logs import JsonFormatter
from breachgrid.platform.settings import Settings

SCHEMA = MIGRATIONS.parents[1] / "contracts" / "schema.sql"


def structure(connection) -> dict[str, str]:
    rows = connection.execute(
        "SELECT name, sql FROM sqlite_master WHERE sql IS NOT NULL "
        "AND name NOT LIKE 'sqlite_%' AND name != 'alembic_version'"
    )
    return {name: re.sub(r"\s+", " ", re.sub(r"--.*", "", sql)).strip() for name, sql in rows}


@pytest.mark.sqlite_only
def test_migrations_produce_the_contract(database):
    expected = sqlite3.connect(":memory:")
    expected.executescript(SCHEMA.read_text(encoding="utf-8"))
    actual = sqlite3.connect(database.path)
    assert structure(actual) == structure(expected)
    actual.close(), expected.close()


def test_migrating_twice_is_harmless(database):
    database.migrate()
    assert database.is_ready()


@pytest.mark.sqlite_only
def test_every_connection_enforces_the_database_rules(database):
    with database.read() as connection:
        for pragma in ("foreign_keys", "recursive_triggers"):
            assert connection.exec_driver_sql(f"PRAGMA {pragma}").scalar() == 1


def test_health(client):
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200


def test_not_ready_with_an_outdated_database(client, database):
    with database.write() as connection:
        connection.exec_driver_sql("UPDATE alembic_version SET version_num = '0000'")
    assert client.get("/health/ready").status_code == 503
    assert client.get("/health/live").status_code == 200


def test_a_missing_database_is_not_created_by_accident(tmp_path):
    missing = Database(tmp_path / "breachgrid.db")
    assert not missing.is_ready()
    assert not missing.path.exists()


@pytest.mark.parametrize("path", ["/", "/api/v1/session", "/api/v1/nothing"])
def test_security_headers_are_on_every_response(client, path):
    response = client.get(path)
    policy = response.headers["Content-Security-Policy"]
    assert "unsafe" not in policy
    assert "frame-ancestors 'none'" in policy
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert len(response.headers["X-Request-ID"]) == 32
    if path.startswith("/api"):
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["Content-Type"] == "application/problem+json"
        assert response.json()["request_id"] == response.headers["X-Request-ID"]


def test_unknown_host_names_are_refused(client):
    assert client.get("/health/live", headers={"Host": "attacker.example"}).status_code == 400


def test_generated_api_pages_are_off(client):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_large_requests_are_refused(client):
    def chunks():
        yield b'{"email":"a@b.c","password":"'
        for _ in range(70):
            yield b"x" * 1024
        yield b'"}'

    headers = {"Content-Type": "application/json"}
    assert client.post("/api/v1/session", content=b"x" * 70_000, headers=headers).status_code == 413
    assert client.post("/api/v1/session", content=chunks(), headers=headers).status_code == 413


def test_errors_do_not_leak_details(app, client):
    app.router.routes.insert(0, app.router.routes.pop())  # keep the web app mounted, test routes first

    @app.get("/boom", dependencies=[Depends(public)])
    def boom() -> None:
        raise RuntimeError("secret detail")

    @app.get("/locked", dependencies=[Depends(public)])
    def locked() -> None:
        raise OperationalError("SELECT secret", {}, sqlite3.OperationalError("database is locked"))

    app.router.routes.append(app.router.routes.pop(0))
    crash, busy = client.get("/boom"), client.get("/locked")
    assert (crash.status_code, busy.status_code) == (500, 503)
    assert "secret" not in crash.text + busy.text
    assert busy.headers["Retry-After"]


def test_logs_are_json_without_secrets(client, sign_in, passwords, caplog):
    with caplog.at_level(logging.INFO):
        csrf = sign_in()
    text = "\n".join(JsonFormatter().format(record) for record in caplog.records)
    assert any(json.loads(line)["message"] == "request" for line in text.splitlines())
    for secret in (csrf, *passwords.values(), *client.cookies.values()):
        assert secret not in text


@pytest.mark.parametrize(
    "unsafe",
    [
        {"host": "0.0.0.0"},
        {"host": "breachgrid.example"},
        {"allowed_hosts": ["*"]},
        {"trusted_proxy": "*"},
    ],
)
def test_unsafe_settings_refuse_to_start(unsafe):
    with pytest.raises(ValidationError):
        Settings(**unsafe)


def test_only_one_process_is_allowed(monkeypatch):
    monkeypatch.setenv("WEB_CONCURRENCY", "4")
    with pytest.raises(ValidationError, match="one process"):
        Settings()


def test_public_address_is_allowed_behind_tls():
    assert Settings(host="0.0.0.0", behind_tls=True).host == "0.0.0.0"


def test_ids_are_uuid_version_7():
    identifier = UUID(new_id())
    assert (identifier.version, identifier.variant) == (7, "specified in RFC 4122")


def test_limiter_window_slides_and_forgets():
    clock = [0.0]
    limiter = AttemptLimiter(limit=2, window=10, clock=lambda: clock[0])
    assert [limiter.take("a"), limiter.take("a")] == [0, 0]
    assert limiter.take("a") > 0
    clock[0] = 10.0
    assert limiter.take("a") == 0
    for number in range(10_002):
        limiter.take(str(number))
    clock[0] = 100.0
    limiter.take("b")
    assert len(limiter._attempts) == 1


def test_browsers_are_told_to_use_https_behind_a_proxy(settings, identity):
    app = create_app(settings.model_copy(update={"behind_tls": True}), identity)
    with TestClient(app, base_url="https://testserver") as client:
        assert "max-age" in client.get("/health/live").headers["Strict-Transport-Security"]
