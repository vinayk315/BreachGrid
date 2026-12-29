"""Runs migrations on the connection opened by breachgrid.platform.database."""

from alembic import context

context.configure(connection=context.config.attributes["connection"], target_metadata=None)
context.run_migrations()
