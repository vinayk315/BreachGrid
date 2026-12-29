"""Real responses must match contracts/openapi.yaml."""

import re

import pytest
import yaml
from fastapi.routing import APIRoute
from jsonschema import Draft202012Validator, FormatChecker

from breachgrid.alerts.rules import Severity, Status
from breachgrid.identity.rules import Role
from breachgrid.platform.limits import AttemptLimiter
from tests.test_permissions import api_routes
from tests.test_platform import SCHEMA

CONTRACT = yaml.safe_load((SCHEMA.parent / "openapi.yaml").read_text(encoding="utf-8"))
METHODS = {"get", "post", "put", "patch", "delete"}


def check(response) -> None:
    path = re.sub(r"^/api/v1", "", response.request.url.path)
    path = re.sub(r"[0-9a-f]{8}-[0-9a-f-]{27}", "{id}", path)
    documented = CONTRACT["paths"][path][response.request.method.lower()]["responses"]
    definition = documented[str(response.status_code)]
    if "$ref" in definition:
        definition = CONTRACT["components"]["responses"][definition["$ref"].rsplit("/", 1)[1]]
    for header in definition.get("headers", {}):
        assert header in response.headers
    if "content" not in definition:
        assert response.content == b""
        return
    ((media_type, content),) = definition["content"].items()
    assert response.headers["Content-Type"].split(";")[0] == media_type
    schema = {**content["schema"], "components": CONTRACT["components"]}
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(response.json())


def test_routes_and_contract_agree(app):
    built = {
        (method, path.removeprefix("/api/v1"))
        for (method, path), route in api_routes(app).items()
        if isinstance(route, APIRoute) and path.startswith("/api/")
    }
    contract = {
        (method.upper(), path)
        for path, item in CONTRACT["paths"].items()
        for method in item
        if method in METHODS
    }
    assert built == contract


def test_session_responses(client, passwords):
    url = "/api/v1/session"
    good = {"email": "admin@example.com", "password": passwords[Role.ADMIN]}
    check(client.get(url))
    check(client.post(url, json={}))
    check(client.post(url, json=good, headers={"Sec-Fetch-Site": "cross-site"}))
    signed_in = client.post(url, json=good)
    check(signed_in)
    check(client.get(url))
    check(client.get("/api/v1/audit"))
    check(client.delete(url))
    check(client.delete(url, headers={"X-CSRF-Token": signed_in.json()["csrf_token"]}))
    check(client.get("/api/v1/audit"))
    for _ in range(11):
        response = client.post(url, json={**good, "password": "wrong"})
        check(response)
    assert response.status_code == 429


def test_audit_is_refused_for_other_roles(client, sign_in):
    sign_in(Role.VIEWER)
    response = client.get("/api/v1/audit")
    assert response.status_code == 403
    check(response)


@pytest.mark.parametrize(("name", "values"), [("Role", Role), ("Status", Status), ("Severity", Severity)])
def test_enums_match_the_contract(name, values):
    assert CONTRACT["components"]["schemas"][name]["enum"] == [value.value for value in values]


def test_building_and_alert_responses(client, sign_in, office, send):
    headers = {"X-CSRF-Token": sign_in(Role.ADMIN)}
    check(send())
    check(send(host="nowhere"))
    check(send(title=""))
    check(client.post("/api/v1/ingest/alerts", json={}))
    state = client.get("/api/v1/state")
    check(state)
    alert, asset = state.json()["alerts"][0], state.json()["assets"][0]
    url, version = f"/api/v1/alerts/{alert['id']}", {"version": alert["version"]}
    check(client.get("/api/v1/alerts", params={"limit": 1}))
    check(client.get("/api/v1/alerts", params={"limit": 0}))
    check(client.patch(url, json={**version, "status": "resolved", "note": "x"}, headers=headers))
    check(client.patch(url, json={**version, "status": "acknowledged"}, headers=headers))
    check(client.patch(url, json=version, headers=headers))
    check(client.get(url))
    check(client.get("/api/v1/alerts/019b0000-0000-7000-8000-000000000099"))
    url = f"/api/v1/assets/{asset['id']}"
    check(client.patch(url, json={"version": 1, "owner": "Team"}, headers=headers))
    check(client.patch(url, json={"version": 1, "owner": "Team"}, headers=headers))
    check(client.patch(url, json={"version": 2}, headers=headers))


def test_too_many_alerts_from_one_source(app, client, office, send):
    app.state.intake_limit = AttemptLimiter(limit=1, window=60)
    assert send().status_code == 202
    response = send()
    assert response.status_code == 429
    check(response)
