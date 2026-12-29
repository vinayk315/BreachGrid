"""Who may do what, and how long a session lasts."""

import hashlib
import hmac
from datetime import datetime, timedelta
from enum import StrEnum

IDLE_LIMIT = timedelta(minutes=30)
ABSOLUTE_LIMIT = timedelta(hours=12)
SEEN_RESOLUTION = timedelta(minutes=1)  # avoids a database write on every request


class Role(StrEnum):
    VIEWER = "viewer"
    ANALYST = "analyst"
    ADMIN = "admin"


class Permission(StrEnum):
    VIEW = "view"
    HANDLE_ALERTS = "handle_alerts"
    EDIT_ASSETS = "edit_assets"
    READ_AUDIT = "read_audit"


# The only place permissions are defined. Anything not listed is denied.
GRANTS: dict[Role, frozenset[Permission]] = {
    Role.VIEWER: frozenset({Permission.VIEW}),
    Role.ANALYST: frozenset({Permission.VIEW, Permission.HANDLE_ALERTS}),
    Role.ADMIN: frozenset(
        {Permission.VIEW, Permission.HANDLE_ALERTS, Permission.EDIT_ASSETS, Permission.READ_AUDIT}
    ),
}


def allowed(role: Role, permission: Permission) -> bool:
    return permission in GRANTS[role]


def session_is_live(now: datetime, last_seen_at: datetime, expires_at: datetime) -> bool:
    return now < expires_at and now - last_seen_at < IDLE_LIMIT


def password_problem(password: str, email: str) -> str | None:
    """Why a new password is too easy to guess, or None. Length matters more than symbols."""
    if len(password) < 12:
        return "use at least 12 characters"
    if len(password) > 256:
        return "use at most 256 characters"
    if len(set(password.lower())) < 5:
        return "use more different characters"
    account = email.partition("@")[0].strip().lower()
    if len(account) >= 4 and account in password.lower():
        return "leave your email address out of it"
    if any(word in password.lower() for word in ("password", "breachgrid", "qwerty", "123456")):
        return "leave out words and number runs that attackers try first"
    return None


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def csrf_token(session_token: str) -> str:
    """Tied to one session, and cannot be turned back into the session token."""
    return hmac.new(session_token.encode(), b"breachgrid-csrf", hashlib.sha256).hexdigest()
