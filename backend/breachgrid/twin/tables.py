from sqlalchemy import Column, Float, Integer, Table, Text

from breachgrid.platform.database import metadata

spaces = Table(
    "spaces",
    metadata,
    Column("id", Text, primary_key=True),
    Column("parent_id", Text),
    Column("kind", Text),
    Column("name", Text),
    Column("x", Float),
    Column("y", Float),
    Column("z", Float),
    Column("width", Float),
    Column("depth", Float),
    Column("height", Float),
)

assets = Table(
    "assets",
    metadata,
    Column("id", Text, primary_key=True),
    Column("room_id", Text),
    Column("hostname", Text),
    Column("ip", Text),
    Column("kind", Text),
    Column("criticality", Integer),
    Column("owner", Text),
    Column("x", Float),
    Column("z", Float),
    Column("version", Integer),
    Column("updated_at", Text),
)
