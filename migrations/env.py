"""Run migrations against DATABASE_URL using the models' metadata."""

from logging.config import fileConfig

from alembic import context

from kinsenas import models  # noqa: F401 (registers every table on Base.metadata)
from kinsenas.db import Base, engine

if context.config.config_file_name:
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)

with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
