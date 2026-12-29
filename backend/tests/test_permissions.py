"""Every route must state who may call it, and every role is tried on every route (R10)."""

import pytest
from fastapi.routing import APIRoute

from sentinel.identity.access import public, signed_in
from sentinel.identity.rules import GRANTS, Permission, Role, allowed

# The full matrix from docs/SECURITY-DESIGN.md. Adding a route means adding a line here.
EVERYONE = set(Role)
EXPECTED = {
    ("POST", "/api/v1/session"): "public",
    ("GET", "/api/v1/session"): EVERYONE,
    ("DELETE", "/api/v1/session"): EVERYONE,
    ("GET", "/api/v1/audit"): {Role.ADMIN},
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
        expected = public if EXPECTED[key] == "public" else signed_in
        assert expected in calls, f"{key} has no access rule"


PROTECTED = [key for key, access in EXPECTED.items() if access != "public"]


@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_protected_routes_need_a_session(client, method, path):
    assert client.request(method, path).status_code == 401


@pytest.mark.parametrize("role", Role)
@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_role_and_route_matrix(client, sign_in, role, method, path):
    csrf = sign_in(role)
    status = client.request(method, path, headers={"X-CSRF-Token": csrf}).status_code
    assert (status != 403) == (role in EXPECTED[method, path])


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
