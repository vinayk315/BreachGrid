"""Sign-in and permission checks for routes. Every route needs one: tests fail for a route without it."""

import hmac
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request

from breachgrid.identity.rules import Permission, allowed
from breachgrid.identity.service import Identity, Session
from breachgrid.platform.problems import Problem

COOKIE = "__Host-session"
SAFE_METHODS = {"GET", "HEAD"}


def get_identity(request: Request) -> Identity:
    identity: Identity = request.app.state.identity
    return identity


def signed_in(request: Request, identity: Annotated[Identity, Depends(get_identity)]) -> Session:
    token = request.cookies.get(COOKIE)
    session = identity.find_session(token) if token else None
    if session is None:
        raise Problem(401, "Sign in to continue.")
    if request.method not in SAFE_METHODS:
        sent = request.headers.get("X-CSRF-Token", "")
        if not hmac.compare_digest(sent.encode(), session.csrf_token.encode()):
            raise Problem(403, "The CSRF token is missing or wrong.")
    return session


def requires(permission: Permission) -> Callable[..., Session]:
    def check(session: Annotated[Session, Depends(signed_in)]) -> Session:
        if not allowed(session.user.role, permission):
            raise Problem(403, "Your role does not allow this.")
        return session

    return check


def public() -> None:
    """Marks a route that anyone may call."""
