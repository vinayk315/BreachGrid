"""Initial structure, a fixed copy of contracts/schema.sql at v0.1."""

import sqlite3
from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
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
