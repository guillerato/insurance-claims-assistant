"""Run the migrations on DATABASE_URL, or print their SQL with `alembic upgrade head --sql`."""

import logging

from alembic import context
from sqlalchemy import create_engine, pool

from claims_assistant.adapters.postgres_repository import metadata
from claims_assistant.config import Settings

# Alembic's template calls `fileConfig` instead. That disables the loggers that exist and removes
# the root logger's handlers, pytest's included, so tests that read the log would check nothing.
# This does nothing if logging is already set up.
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

if context.is_offline_mode():
    context.configure(dialect_name="postgresql", target_metadata=metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(
        Settings().database_url.get_secret_value(), poolclass=pool.NullPool, hide_parameters=True
    )
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=metadata)
        with context.begin_transaction():
            context.run_migrations()
