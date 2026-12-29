"""Who may do what, how long a session lasts, and when to stop password guessing."""

import hashlib
import hmac
import threading
import time
from collections import defaultdict
from collections.abc import Callable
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


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def csrf_token(session_token: str) -> str:
    """Tied to one session, and cannot be turned back into the session token."""
    return hmac.new(session_token.encode(), b"sentinel-csrf", hashlib.sha256).hexdigest()


class AttemptLimiter:
    """Allows a number of attempts per key within a sliding window."""

    def __init__(self, limit: int, window: float, clock: Callable[[], float] = time.monotonic) -> None:
        self._limit = limit
        self._window = window
        self._clock = clock
        self._attempts: defaultdict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    def take(self, key: str) -> int:
        """Count one attempt. Returns 0 when allowed, otherwise the seconds to wait."""
        with self._lock:
            now = self._clock()
            if len(self._attempts) > 10_000:
                self._forget_expired(now)
            recent = [at for at in self._attempts[key] if now - at < self._window]
            self._attempts[key] = recent
            if len(recent) >= self._limit:
                return max(1, int(recent[0] + self._window - now) + 1)
            recent.append(now)
            return 0

    def reset(self, key: str) -> None:
        with self._lock:
            self._attempts.pop(key, None)

    def _forget_expired(self, now: float) -> None:
        for key in [k for k, times in self._attempts.items() if not times or now - times[-1] >= self._window]:
            del self._attempts[key]
