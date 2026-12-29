"""Users and sessions."""

import secrets
import threading
from dataclasses import dataclass
from datetime import datetime

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import Connection, delete, insert, select, update

from breachgrid.audit import service as audit
from breachgrid.identity.rules import (
    ABSOLUTE_LIMIT,
    IDLE_LIMIT,
    SEEN_RESOLUTION,
    Role,
    csrf_token,
    password_problem,
    session_is_live,
    token_hash,
)
from breachgrid.identity.tables import sessions, users
from breachgrid.platform.clock import from_text, new_id, now, to_text
from breachgrid.platform.database import Database
from breachgrid.platform.limits import AttemptLimiter


@dataclass(frozen=True)
class User:
    id: str
    email: str
    name: str
    role: Role
    disabled: bool


@dataclass(frozen=True)
class Session:
    user: User
    token: str
    expires_at: datetime

    @property
    def csrf_token(self) -> str:
        return csrf_token(self.token)


class TooManyAttempts(Exception):
    def __init__(self, retry_after: int) -> None:
        super().__init__(retry_after)
        self.retry_after = retry_after


class UserError(Exception):
    """A user-management request that cannot be carried out."""


class Identity:
    def __init__(self, database: Database, hasher: PasswordHasher | None = None) -> None:
        self._database = database
        self._hasher = hasher or PasswordHasher()
        # Checked for unknown accounts, so the response time does not reveal which accounts exist.
        self._decoy = self._hasher.hash(secrets.token_urlsafe(32))
        self._hashing = threading.BoundedSemaphore(4)  # each check uses 64 MB of memory
        self._by_account = AttemptLimiter(limit=10, window=15 * 60)
        self._by_address = AttemptLimiter(limit=30, window=15 * 60)

    # sessions ---------------------------------------------------------------

    def sign_in(self, email: str, password: str, address: str) -> Session | None:
        """A new session, or None. The caller must not say which part was wrong."""
        account = email.strip().lower()
        wait = self._by_address.take(address) or self._by_account.take(account)
        if wait:
            raise TooManyAttempts(wait)
        with self._database.read() as connection:
            row = connection.execute(select(users).where(users.c.email == account)).one_or_none()
        matches = self._matches(row.password_hash if row else self._decoy, password)
        if row is None or not matches or row.disabled_at is not None:
            with self._database.write() as connection:
                audit.record(
                    connection,
                    "system",
                    "session.refused",
                    row.id if row else "unknown",
                    {"address": address},
                )
            return None

        self._by_account.reset(account)
        return self._start_session(row.id, address, "password", row.password_hash)

    def sign_in_company(self, email: str, address: str) -> Session | None:
        """A session for someone whose identity the company's sign-in service has already proven."""
        with self._database.read() as connection:
            row = connection.execute(
                select(users).where(users.c.email == email.strip().lower())
            ).one_or_none()
        if row is None or row.disabled_at is not None:
            with self._database.write() as connection:
                audit.record(
                    connection,
                    "system",
                    "session.refused",
                    row.id if row else "unknown",
                    {"address": address},
                )
            return None
        return self._start_session(row.id, address, "company")

    def _start_session(
        self, user_id: str, address: str, method: str, checked_hash: str | None = None
    ) -> Session | None:
        token = secrets.token_urlsafe(32)
        moment = now()
        with self._database.write() as connection:
            # Read again under the write lock: the account may have changed while the person was checked.
            current = connection.execute(select(users).where(users.c.id == user_id)).one_or_none()
            if current is None or current.disabled_at:
                return None
            if checked_hash is not None and current.password_hash != checked_hash:
                return None
            _delete_dead_sessions(connection, moment)
            connection.execute(
                insert(sessions).values(
                    token_hash=token_hash(token),
                    user_id=user_id,
                    created_at=to_text(moment),
                    last_seen_at=to_text(moment),
                    expires_at=to_text(moment + ABSOLUTE_LIMIT),
                )
            )
            audit.record(
                connection, user_id, "session.started", user_id, {"address": address, "method": method}
            )
        return Session(_user(current), token, moment + ABSOLUTE_LIMIT)

    def find_session(self, token: str, active: bool = True) -> Session | None:
        """The live session. With active=False, looking it up does not count as activity."""
        moment = now()
        key = sessions.c.token_hash == token_hash(token)
        with self._database.read() as connection:
            row = connection.execute(
                select(users, sessions.c.last_seen_at, sessions.c.expires_at)
                .join_from(sessions, users)
                .where(key)
            ).one_or_none()
        if row is None or row.disabled_at is not None:
            return None
        last_seen, expires = from_text(row.last_seen_at), from_text(row.expires_at)
        if not session_is_live(moment, last_seen, expires):
            return None
        if active and moment - last_seen >= SEEN_RESOLUTION:
            with self._database.write() as connection:
                connection.execute(update(sessions).where(key).values(last_seen_at=to_text(moment)))
        return Session(_user(row), token, expires)

    def sign_out(self, session: Session) -> None:
        with self._database.write() as connection:
            connection.execute(delete(sessions).where(sessions.c.token_hash == token_hash(session.token)))
            audit.record(connection, session.user.id, "session.ended", session.user.id)

    # user management (command line in v0.1) ----------------------------------

    def list_users(self) -> list[User]:
        with self._database.read() as connection:
            return [_user(row) for row in connection.execute(select(users).order_by(users.c.email))]

    def add_user(self, email: str, name: str, role: Role, password: str) -> None:
        account = email.strip().lower()
        local, _, domain = account.partition("@")
        if not local or not domain or len(account) > 254 or any(c.isspace() for c in account):
            raise UserError(f"{email!r} is not an email address")
        if not name.strip():
            raise UserError("a name is required")
        _check_password(password, account)
        user_id = new_id()
        with self._database.write() as connection:
            if connection.execute(select(users.c.id).where(users.c.email == account)).first():
                raise UserError(f"{account} already exists")
            connection.execute(
                insert(users).values(
                    id=user_id,
                    email=account,
                    name=name.strip(),
                    role=role.value,
                    password_hash=self._hasher.hash(password),
                )
            )
            audit.record(connection, "system", "user.created", user_id, {"role": role.value})

    def reset_password(self, email: str, password: str) -> None:
        _check_password(password, email)
        with self._database.write() as connection:
            user_id = _require_user(connection, email)
            connection.execute(
                update(users).where(users.c.id == user_id).values(password_hash=self._hasher.hash(password))
            )
            connection.execute(delete(sessions).where(sessions.c.user_id == user_id))
            audit.record(connection, "system", "user.password_reset", user_id)

    def set_disabled(self, email: str, disabled: bool) -> None:
        with self._database.write() as connection:
            user_id = _require_user(connection, email)
            connection.execute(
                update(users)
                .where(users.c.id == user_id)
                .values(disabled_at=to_text(now()) if disabled else None)
            )
            if disabled:
                connection.execute(delete(sessions).where(sessions.c.user_id == user_id))
            audit.record(connection, "system", "user.disabled" if disabled else "user.enabled", user_id)

    def _matches(self, stored: str, password: str) -> bool:
        with self._hashing:
            try:
                return self._hasher.verify(stored, password)
            except (VerificationError, InvalidHashError):
                return False


def find_user(connection: Connection, user_id: str) -> User | None:
    row = connection.execute(select(users).where(users.c.id == user_id)).one_or_none()
    return _user(row) if row else None


def people(connection: Connection) -> list[User]:
    return [_user(row) for row in connection.execute(select(users).order_by(users.c.name))]


def _user(row: object) -> User:
    values = row._mapping  # type: ignore[attr-defined]
    return User(
        id=values["id"],
        email=values["email"],
        name=values["name"],
        role=Role(values["role"]),
        disabled=values["disabled_at"] is not None,
    )


def _check_password(password: str, email: str) -> None:
    problem = password_problem(password, email)
    if problem:
        raise UserError(f"that password is too easy to guess: {problem}")


def _require_user(connection: Connection, email: str) -> str:
    account = email.strip().lower()
    user_id = connection.execute(select(users.c.id).where(users.c.email == account)).scalar_one_or_none()
    if user_id is None:
        raise UserError(f"{account} does not exist")
    return str(user_id)


def _delete_dead_sessions(connection: Connection, moment: datetime) -> None:
    connection.execute(
        delete(sessions).where(
            (sessions.c.expires_at <= to_text(moment))
            | (sessions.c.last_seen_at <= to_text(moment - IDLE_LIMIT))
        )
    )
