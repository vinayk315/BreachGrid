"""Every route must state who may call it, and every role is tried on every route (R10)."""

import pytest
from fastapi.routing import APIRoute

from breachgrid.alerts.routes import from_source
from breachgrid.identity.access import public, signed_in
from breachgrid.identity.rules import GRANTS, Permission, Role, allowed

# The full matrix from docs/SECURITY-DESIGN.md. Adding a route means adding a line here.
EVERYONE = set(Role)
EXPECTED = {
    ("POST", "/api/v1/session"): "public",
    ("GET", "/api/v1/session/methods"): "public",
    ("GET", "/api/v1/session/company"): "public",
    ("GET", "/api/v1/session/company/callback"): "public",
    ("GET", "/api/v1/session"): EVERYONE,
    ("DELETE", "/api/v1/session"): EVERYONE,
    ("GET", "/api/v1/audit"): {Role.ADMIN},
    ("GET", "/api/v1/state"): EVERYONE,
    ("GET", "/api/v1/stream"): EVERYONE,
    ("GET", "/api/v1/alerts"): EVERYONE,
    ("GET", "/api/v1/alerts/{id}"): EVERYONE,
    ("PATCH", "/api/v1/alerts/{id}"): {Role.ANALYST, Role.ADMIN},
    ("PATCH", "/api/v1/assets/{id}"): {Role.ADMIN},
    ("DELETE", "/api/v1/assets/{id}"): {Role.ADMIN},
    ("POST", "/api/v1/assets"): {Role.ADMIN},
    ("POST", "/api/v1/assets/import"): {Role.ADMIN},
    ("POST", "/api/v1/spaces"): {Role.ADMIN},
    ("PATCH", "/api/v1/spaces/{id}"): {Role.ADMIN},
    ("DELETE", "/api/v1/spaces/{id}"): {Role.ADMIN},
    ("GET", "/api/v1/assistant"): EVERYONE,
    ("POST", "/api/v1/alerts/{id}/explanation"): {Role.ANALYST, Role.ADMIN},
    ("GET", "/api/v1/incidents"): EVERYONE,
    ("GET", "/api/v1/incidents/{id}"): EVERYONE,
    ("POST", "/api/v1/incidents"): {Role.ANALYST, Role.ADMIN},
    ("PATCH", "/api/v1/incidents/{id}"): {Role.ANALYST, Role.ADMIN},
    ("POST", "/api/v1/demo"): {Role.ADMIN},
    ("POST", "/api/v1/ingest/alerts"): "source",
    ("GET", "/health/live"): "public",
    ("GET", "/health/ready"): "public",
}


def api_routes(app):
    """Every route, including those inside included routers."""

    def walk(routes, prefix=""):
        for route in routes:
            if isinstance(route, APIRoute):
                yield prefix + route.path, route
            elif hasattr(route, "original_router"):
                yield from walk(route.original_router.routes, route.include_context.prefix)

    return {(method, path): route for path, route in walk(app.routes) for method in route.methods}


def dependencies(dependant):
    for child in dependant.dependencies:
        yield child.call
        yield from dependencies(child)


def test_every_route_is_in_the_matrix(app):
    assert set(api_routes(app)) == set(EXPECTED)


def test_every_route_declares_its_access(app):
    for key, route in api_routes(app).items():
        calls = set(dependencies(route.dependant))
        expected = {"public": public, "source": from_source}.get(str(EXPECTED[key]), signed_in)
        assert expected in calls, f"{key} has no access rule"


PROTECTED = [key for key, access in EXPECTED.items() if isinstance(access, set)]
ANY_ID = "019b0000-0000-7000-8000-000000000099"


def call(client, method, path, **options):
    # An unknown cursor makes the stream answer once and end.
    body = {"version": 1, "note": "x", "owner": "x"} if method == "PATCH" else None
    return client.request(
        method, path.replace("{id}", ANY_ID), json=body, params={"after": "unknown"}, **options
    )


@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_protected_routes_need_a_session(client, method, path):
    assert call(client, method, path).status_code == 401


@pytest.mark.parametrize("role", Role)
@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_role_and_route_matrix(client, sign_in, role, method, path):
    csrf = sign_in(role)
    status = call(client, method, path, headers={"X-CSRF-Token": csrf}).status_code
    assert (status != 403) == (role in EXPECTED[method, path])
    assert status not in {401, 500}


def test_grants_match_the_design():
    table = {
        Permission.VIEW: {Role.VIEWER, Role.ANALYST, Role.ADMIN},
        Permission.HANDLE_ALERTS: {Role.ANALYST, Role.ADMIN},
        Permission.EDIT_ASSETS: {Role.ADMIN},
        Permission.READ_AUDIT: {Role.ADMIN},
    }
    assert set(table) == set(Permission)
    assert set(GRANTS) == set(Role)
    for permission, roles in table.items():
        assert {role for role in Role if allowed(role, permission)} == roles
