"""Real responses must match contracts/openapi.yaml."""

import re

import pytest
import yaml
from fastapi.routing import APIRoute
from jsonschema import Draft202012Validator, FormatChecker

from sentinel.identity.rules import Role
from tests.test_permissions import api_routes
from tests.test_platform import SCHEMA

CONTRACT = yaml.safe_load((SCHEMA.parent / "openapi.yaml").read_text(encoding="utf-8"))
METHODS = {"get", "post", "put", "patch", "delete"}

# In the contract but built in M1. Remove a line when its route is added.
PLANNED = {
    ("GET", "/state"),
    ("GET", "/stream"),
    ("PATCH", "/assets/{id}"),
    ("GET", "/alerts"),
    ("GET", "/alerts/{id}"),
    ("PATCH", "/alerts/{id}"),
    ("POST", "/ingest/alerts"),
}


def check(response) -> None:
    path = re.sub(r"^/api/v1", "", response.request.url.path)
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
    assert built | PLANNED == contract
    assert not built & PLANNED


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


@pytest.mark.parametrize("name", ["Role"])
def test_enums_match_the_contract(name):
    assert CONTRACT["components"]["schemas"][name]["enum"] == [role.value for role in Role]
