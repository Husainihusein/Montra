"""Fixtures for the opt-in PostgreSQL integration tests.

Without MONTRA_TEST_DATABASE_URL every test here is skipped and nothing connects, so the
default suite stays database-independent. With it, the four checks in postgres_safety.py must
all pass before anything else happens; any failure stops the whole run (it never skips
quietly). Only then are the migrations applied to that test database.

Each test runs inside one outer transaction that is rolled back afterwards (the session joins
it with savepoints), so even the test database keeps no rows.
"""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from postgres_safety import TEST_URL_VARIABLE, UnsafeTestDatabaseError, check_connection, check_url

BACKEND_DIR = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def pg_engine() -> Iterator[Engine]:
    test_url = os.environ.get(TEST_URL_VARIABLE)
    if not test_url:
        pytest.skip(f"{TEST_URL_VARIABLE} is not set")
    try:
        url = check_url(test_url, os.environ.get("DATABASE_URL"))  # checks 1 and 2
        engine = create_engine(url, poolclass=NullPool)
        with engine.connect() as connection:
            check_connection(connection)  # checks 3 and 4, before any other statement
    except UnsafeTestDatabaseError as error:
        pytest.exit(f"Refusing to run PostgreSQL tests: {error}", returncode=2)

    migration = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env={**os.environ, "DATABASE_URL": test_url},
        capture_output=True,
        text=True,
    )
    if migration.returncode != 0:
        pytest.exit(f"Could not migrate the test database:\n{migration.stderr}", returncode=2)

    yield engine
    engine.dispose()


@pytest.fixture
def pg_session(pg_engine: Engine) -> Iterator[Session]:
    """A session whose every change is rolled back when the test ends."""
    with pg_engine.connect() as connection:
        outer = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            outer.rollback()
