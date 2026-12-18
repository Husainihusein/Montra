"""Shared pytest fixtures."""

from collections.abc import Iterator
from unittest.mock import MagicMock

import pytest
from sqlalchemy.orm import Session

from app.database import get_db
from app.main import app


@pytest.fixture
def db_session() -> Iterator[MagicMock]:
    """Replace the real database session with a mock for the duration of one test.

    Endpoints receive this mock through get_db(), so no PostgreSQL server is used and
    tests can check which session methods (add, commit, rollback) were called.
    """
    session = MagicMock(spec=Session)
    app.dependency_overrides[get_db] = lambda: session
    yield session
    app.dependency_overrides.pop(get_db, None)
