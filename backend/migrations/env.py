"""Runs migrations on the connection opened by sentinel.platform.database."""

from alembic import context

context.configure(connection=context.config.attributes["connection"], target_metadata=None)
context.run_migrations()
