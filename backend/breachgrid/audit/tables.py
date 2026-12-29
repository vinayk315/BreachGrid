from sqlalchemy import Column, Integer, Table, Text

from breachgrid.platform.database import metadata

audit_log = Table(
    "audit_log",
    metadata,
    Column("seq", Integer, primary_key=True),
    Column("at", Text),
    Column("actor", Text),
    Column("action", Text),
    Column("subject", Text),
    Column("detail", Text),
    Column("prev_hash", Text),
    Column("hash", Text),
)
