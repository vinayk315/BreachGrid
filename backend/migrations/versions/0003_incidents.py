"""Group alerts into incidents."""

from alembic import op

revision = "0003"
down_revision = "0002"

STATEMENTS = """
CREATE TABLE incidents (
  id         TEXT PRIMARY KEY,
  title      TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 120),
  status     TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','closed')),
  owner_id   TEXT REFERENCES users(id) ON DELETE SET NULL,
  created_at TEXT NOT NULL,
  closed_at  TEXT,
  version    INTEGER NOT NULL DEFAULT 1,
  CHECK ((status = 'closed') = (closed_at IS NOT NULL))
);
CREATE TABLE incident_alerts (
  alert_id    TEXT PRIMARY KEY REFERENCES alerts(id) ON DELETE CASCADE,
  incident_id TEXT NOT NULL REFERENCES incidents(id) ON DELETE CASCADE
) WITHOUT ROWID;
CREATE INDEX incident_alerts_incident ON incident_alerts(incident_id);
"""


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        return  # part of 0001 there
    for statement in STATEMENTS.split(";\n"):
        if statement.strip():
            op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("restore a backup instead")
