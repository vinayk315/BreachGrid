"""Initial structure, a fixed copy of contracts/schema.sql at v0.1."""

import sqlite3
from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        # PostgreSQL support began after 0003, so this file already contains 0002 and 0003.
        statements = Path(__file__).with_suffix(".postgresql.sql").read_text(encoding="utf-8")
        # Straight to the driver, because SQLAlchemy would read the % signs as placeholders.
        op.get_bind().connection.driver_connection.execute(statements)
        return
    statement = ""
    for line in Path(__file__).with_suffix(".sql").read_text(encoding="utf-8").splitlines(keepends=True):
        if not statement and line.lstrip().startswith(("--", "PRAGMA")):
            continue
        statement += line
        if sqlite3.complete_statement(statement):
            op.get_bind().exec_driver_sql(statement)
            statement = ""


def downgrade() -> None:
    raise NotImplementedError("restore a backup instead")
