from sqlalchemy import Column, Integer, Table, Text

from breachgrid.platform.database import metadata

sources = Table(
    "sources",
    metadata,
    Column("id", Text, primary_key=True),
    Column("name", Text),
    Column("key_hash", Text),
    Column("disabled_at", Text),
)

alerts = Table(
    "alerts",
    metadata,
    Column("id", Text, primary_key=True),
    Column("source_id", Text),
    Column("asset_id", Text),
    Column("reported_host", Text),
    Column("rule", Text),
    Column("title", Text),
    Column("severity", Text),
    Column("technique", Text),
    Column("evidence", Text),
    Column("status", Text),
    Column("assignee_id", Text),
    Column("count", Integer),
    Column("first_seen_at", Text),
    Column("last_seen_at", Text),
    Column("closed_at", Text),
    Column("version", Integer),
)

deliveries = Table(
    "deliveries",
    metadata,
    Column("source_id", Text, primary_key=True),
    Column("external_id", Text, primary_key=True),
    Column("alert_id", Text),
    Column("received_at", Text),
)
