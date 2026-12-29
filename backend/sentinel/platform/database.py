"""Database access. Every connection enforces the rules that contracts/schema.sql relies on."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, Engine, MetaData, create_engine, event, make_url, text

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"

metadata = MetaData()

WRITE_LOCK = 0x53454E54
POSTGRESQL = {
    "connect_timeout": 5,
    "options": "-c statement_timeout=30000 -c lock_timeout=5000 -c timezone=UTC",
}


class Database:
    """SQLite in one file, or PostgreSQL when a URL is given."""

    def __init__(self, path: Path, url: str = "") -> None:
        self.path = path
        self.is_postgresql = bool(url)
        if url:
            self.engine: Engine = create_engine(
                make_url(url).set(drivername="postgresql+psycopg"),
                pool_pre_ping=True,
                connect_args=POSTGRESQL,
            )
            event.listen(self.engine, "begin", _begin_postgresql)
        else:
            self.engine = create_engine(f"sqlite:///{path.as_posix()}")
            event.listen(self.engine, "connect", _configure)
            event.listen(self.engine, "begin", _begin)

    @contextmanager
    def read(self) -> Iterator[Connection]:
        with self.engine.connect() as connection, connection.begin():
            yield connection

    @contextmanager
    def write(self) -> Iterator[Connection]:
        """One transaction that takes the write lock first, so read-then-write steps cannot interleave."""
        with self.engine.connect().execution_options(write=True) as connection, connection.begin():
            yield connection

    def migrate(self) -> None:
        if not self.is_postgresql:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.write() as connection:
            config = _alembic_config()
            config.attributes["connection"] = connection
            command.upgrade(config, "head")

    def is_ready(self) -> bool:
        """True when the database answers and its structure is the one this version expects."""
        if not self.is_postgresql and not self.path.is_file():
            return False
        with self.read() as connection:
            connection.execute(text("SELECT 1"))
            current = MigrationContext.configure(connection).get_current_revision()
        return current == ScriptDirectory.from_config(_alembic_config()).get_current_head()

    def backup(self, target: Path) -> None:
        """A complete copy, safe to take while the service runs."""
        source = sqlite3.connect(self.path)
        copy = sqlite3.connect(target)
        try:
            source.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise RuntimeError("the copy is damaged")
        finally:
            copy.close()
            source.close()

    def close(self) -> None:
        self.engine.dispose()


def _alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", MIGRATIONS.as_posix().replace("%", "%%"))
    return config


def _configure(connection: Any, _record: Any) -> None:
    connection.isolation_level = None  # transactions are started by _begin, not by the driver
    for pragma in (
        "foreign_keys = ON",
        "recursive_triggers = ON",
        "journal_mode = WAL",
        "synchronous = FULL",
        "busy_timeout = 5000",
        "trusted_schema = OFF",
    ):
        connection.execute(f"PRAGMA {pragma}")


def _begin_postgresql(connection: Connection) -> None:
    if connection.get_execution_options().get("write", False):
        # Writers take turns, as they do in SQLite. The audit chain depends on it.
        connection.exec_driver_sql(f"SELECT pg_advisory_xact_lock({WRITE_LOCK})")


def _begin(connection: Connection) -> None:
    write = connection.get_execution_options().get("write", False)
    connection.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")
