"""Database configuration shared by the application and Alembic."""

import os
from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


def get_database_url() -> str:
    """Return the database URL from the DATABASE_URL environment variable.

    Expected format (credentials are never stored in the code):
        postgresql+psycopg://USER:PASSWORD@HOST:PORT/DATABASE
    """
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is not set. Example: "
            "export DATABASE_URL='postgresql+psycopg://montra:<password>@localhost:5433/montra'"
        )
    return database_url


class Base(DeclarativeBase):
    """Parent class for all database models. Base.metadata describes every table."""


# The engine and session factory are created on first use, not at import time,
# so the app (and its tests) can be imported without DATABASE_URL being set.
# lru_cache makes each function build its object once and then return that same object.


@lru_cache
def get_engine() -> Engine:
    """Return the application's single Engine (its connection pool to PostgreSQL)."""
    # pool_pre_ping checks a pooled connection still works before handing it out,
    # e.g. after PostgreSQL has restarted.
    return create_engine(get_database_url(), pool_pre_ping=True)


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    """Return the factory that creates new Session objects bound to the engine."""
    return sessionmaker(bind=get_engine())


def get_db() -> Iterator[Session]:
    """FastAPI dependency: provide one Session per request and always close it afterwards."""
    session_factory = get_session_factory()
    # Leaving the `with` block closes the session, even if the endpoint raised an error.
    with session_factory() as session:
        yield session
