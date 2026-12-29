"""Find the history of one alert quickly."""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        return  # part of 0001 there
    op.execute("CREATE INDEX audit_subject ON audit_log(subject, seq)")


def downgrade() -> None:
    raise NotImplementedError("restore a backup instead")
