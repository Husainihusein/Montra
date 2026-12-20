"""Safety checks that must pass before any test touches a real PostgreSQL database.

The opt-in integration tests (tests/integration/) run only against a dedicated, clearly
identified test database, never Montra's development database. All four checks must pass:

1. The URL's database name ends in "_test" (e.g. montra_test).
2. The URL does not point at the same host, port and database as DATABASE_URL.
3. The server itself reports a database name ending in "_test" (catches a proxy, alias or
   service entry that leads somewhere other than the URL suggests).
4. The database contains the marker table montra_test_database_marker, created once by hand.
   The development database never has it, and the tests never create it.

Checks 1-2 need no connection; checks 3-4 run on a connection before anything else does.
"""

from sqlalchemy import Connection, text
from sqlalchemy.engine import URL, make_url

TEST_URL_VARIABLE = "MONTRA_TEST_DATABASE_URL"
REQUIRED_SUFFIX = "_test"
MARKER_TABLE = "montra_test_database_marker"

_LOOPBACK = {"", "localhost", "127.0.0.1", "::1"}
_DEFAULT_PORT = 5432


class UnsafeTestDatabaseError(Exception):
    """The configured database is not a clearly identified test database."""


def _target(url: URL) -> tuple[str, int, str]:
    """(host, port, database) with loopback spellings and the default port normalized."""
    host = (url.host or "").lower()
    return ("localhost" if host in _LOOPBACK else host, url.port or _DEFAULT_PORT, url.database or "")


def check_url(test_url: str, development_url: str | None) -> URL:
    """Checks 1 and 2 (no connection needed). Returns the parsed test URL."""
    url = make_url(test_url)
    name = url.database or ""
    if not name.endswith(REQUIRED_SUFFIX):
        raise UnsafeTestDatabaseError(
            f"{TEST_URL_VARIABLE} must name a database ending in {REQUIRED_SUFFIX!r} "
            f"(e.g. montra_test); got {name!r}."
        )
    if development_url and _target(url) == _target(make_url(development_url)):
        raise UnsafeTestDatabaseError(
            f"{TEST_URL_VARIABLE} points at the same host, port and database as DATABASE_URL."
        )
    return url


def check_connection(connection: Connection) -> None:
    """Checks 3 and 4, on the server itself."""
    server_name = connection.execute(text("SELECT current_database()")).scalar_one()
    if not server_name.endswith(REQUIRED_SUFFIX):
        raise UnsafeTestDatabaseError(
            f"The server reports database {server_name!r}, which does not end in {REQUIRED_SUFFIX!r}."
        )
    marker = connection.execute(
        text("SELECT to_regclass(:name)"), {"name": f"public.{MARKER_TABLE}"}
    ).scalar_one()
    if marker is None:
        raise UnsafeTestDatabaseError(
            f"Database {server_name!r} has no {MARKER_TABLE} table. Create it once by hand to mark "
            "the database as a dedicated test database (see README)."
        )
