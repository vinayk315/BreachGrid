from sqlalchemy import Column, ForeignKey, Table, Text

from breachgrid.platform.database import metadata

users = Table(
    "users",
    metadata,
    Column("id", Text, primary_key=True),
    Column("email", Text),
    Column("name", Text),
    Column("role", Text),
    Column("password_hash", Text),
    Column("disabled_at", Text),
)

sessions = Table(
    "sessions",
    metadata,
    Column("token_hash", Text, primary_key=True),
    Column("user_id", Text, ForeignKey("users.id")),
    Column("created_at", Text),
    Column("last_seen_at", Text),
    Column("expires_at", Text),
)
