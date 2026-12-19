"""Tests for the database setup. None of them need a running PostgreSQL server."""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app import database

# A made-up URL: creating an Engine does not connect, so no server is needed.
FAKE_URL = "postgresql+psycopg://montra:secret-password@localhost:5433/montra"

BACKEND_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def fresh_database_setup() -> Iterator[None]:
    """Forget any cached engine/session factory before and after each test."""
    database.get_engine.cache_clear()
    database.get_session_factory.cache_clear()
    yield
    database.get_engine.cache_clear()
    database.get_session_factory.cache_clear()


def test_app_imports_without_database_url() -> None:
    # A separate Python process guarantees a clean import with DATABASE_URL unset.
    env = {key: value for key, value in os.environ.items() if key != "DATABASE_URL"}

    result = subprocess.run(
        [sys.executable, "-c", "import app.main, app.models"],
        env=env,
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr


def test_get_engine_without_database_url_raises_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(RuntimeError, match="DATABASE_URL is not set"):
        database.get_engine()


def test_get_engine_uses_database_url_and_hides_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", FAKE_URL)

    engine = database.get_engine()

    assert engine.url.drivername == "postgresql+psycopg"
    assert engine.url.database == "montra"
    # SQLAlchemy masks the password whenever the engine or URL is printed or logged.
    assert "secret-password" not in repr(engine)
    assert "secret-password" not in str(engine.url)


def test_engine_and_session_factory_are_created_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", FAKE_URL)

    assert database.get_engine() is database.get_engine()
    assert database.get_session_factory() is database.get_session_factory()
    assert database.get_session_factory().kw["bind"] is database.get_engine()


def fake_session_factory(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Replace the session factory with a mock and return the mock session it produces."""
    session = MagicMock()
    session.__enter__.return_value = session
    monkeypatch.setattr(database, "get_session_factory", lambda: MagicMock(return_value=session))
    return session


def test_get_db_yields_session_and_closes_it(monkeypatch: pytest.MonkeyPatch) -> None:
    session = fake_session_factory(monkeypatch)

    dependency = database.get_db()
    assert next(dependency) is session
    session.__exit__.assert_not_called()  # Still open while the "request" runs.

    # FastAPI resumes the generator after the response; it then finishes.
    with pytest.raises(StopIteration):
        next(dependency)
    session.__exit__.assert_called_once()


def test_get_db_closes_session_when_endpoint_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    session = fake_session_factory(monkeypatch)

    dependency = database.get_db()
    next(dependency)

    # FastAPI passes an endpoint's exception into the dependency like this.
    with pytest.raises(ValueError):
        dependency.throw(ValueError("endpoint failed"))
    session.__exit__.assert_called_once()


def test_metric_snapshots_has_hostname_timestamp_index() -> None:
    # Must match migration 0003, or alembic --autogenerate would try to drop the index.
    from app.models import MetricSnapshotRecord

    indexes = {index.name: index for index in MetricSnapshotRecord.__table__.indexes}

    index = indexes["ix_metric_snapshots_hostname_timestamp"]
    assert [column.name for column in index.columns] == ["hostname", "timestamp"]
    assert not index.unique
