"""Alembic environment: connects migrations to Montra's database and models."""

from logging.config import fileConfig

from sqlalchemy import create_engine, pool

from alembic import context

# Importing models registers their tables on Base.metadata.
from app import models  # noqa: F401
from app.database import Base, get_database_url

# The Alembic Config object, which gives access to values in alembic.ini.
config = context.config

# Set up Python logging as configured in alembic.ini.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# The tables Alembic compares against the database when autogenerating migrations.
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Write the migration SQL to the terminal instead of running it (alembic ... --sql)."""
    context.configure(
        url=get_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Connect to the database and run the migrations."""
    # The URL comes from DATABASE_URL, not alembic.ini, so no credentials are stored in files.
    connectable = create_engine(get_database_url(), poolclass=pool.NullPool)

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
