from sqlalchemy import Column, Integer, Table, Text

from breachgrid.platform.database import metadata

incidents = Table(
    "incidents",
    metadata,
    Column("id", Text, primary_key=True),
    Column("title", Text),
    Column("status", Text),
    Column("owner_id", Text),
    Column("created_at", Text),
    Column("closed_at", Text),
    Column("version", Integer),
)

incident_alerts = Table(
    "incident_alerts",
    metadata,
    Column("alert_id", Text, primary_key=True),
    Column("incident_id", Text),
)
