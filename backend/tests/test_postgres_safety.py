"""Tests for the integration-test database safety checks. No database is used."""

from unittest.mock import MagicMock

import pytest

from postgres_safety import UnsafeTestDatabaseError, check_connection, check_url

TEST_URL = "postgresql+psycopg://montra:secret@localhost:5433/montra_test"
DEV_URL = "postgresql+psycopg://montra:secret@localhost:5433/montra"


# --- Check 1: the database name ends in _test -------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        DEV_URL,
        "postgresql+psycopg://montra:secret@localhost:5433/montra_testing",
        "postgresql+psycopg://montra:secret@localhost:5433/test_montra",
        "postgresql+psycopg://montra:secret@localhost:5433/",
    ],
)
def test_url_without_test_suffix_is_refused(url: str) -> None:
    with pytest.raises(UnsafeTestDatabaseError, match="_test"):
        check_url(url, None)


def test_test_database_url_is_accepted() -> None:
    assert check_url(TEST_URL, DEV_URL).database == "montra_test"


# --- Check 2: not the same target as DATABASE_URL ---------------------------------


@pytest.mark.parametrize(
    "development_url",
    [
        TEST_URL,
        # Same target written differently: other credentials, driver, loopback spelling.
        "postgresql://someone:else@localhost:5433/montra_test",
        "postgresql+psycopg://montra:secret@127.0.0.1:5433/montra_test",
        "postgresql+psycopg://montra:secret@LOCALHOST:5433/montra_test?sslmode=disable",
    ],
)
def test_url_matching_the_development_database_is_refused(development_url: str) -> None:
    with pytest.raises(UnsafeTestDatabaseError, match="same host, port and database"):
        check_url(TEST_URL, development_url)


def test_default_port_counts_as_5432() -> None:
    with pytest.raises(UnsafeTestDatabaseError):
        check_url("postgresql://u:p@db/montra_test", "postgresql://u:p@db:5432/montra_test")


def test_different_port_is_a_different_target() -> None:
    check_url(TEST_URL, "postgresql+psycopg://montra:secret@localhost:5434/montra_test")


# --- Checks 3 and 4: on the server ------------------------------------------------


def fake_connection(server_name: str, marker: str | None) -> MagicMock:
    connection = MagicMock()
    connection.execute.side_effect = [
        MagicMock(scalar_one=MagicMock(return_value=server_name)),
        MagicMock(scalar_one=MagicMock(return_value=marker)),
    ]
    return connection


def test_server_reporting_another_database_is_refused() -> None:
    # The URL said montra_test, but a proxy or alias led to the development database.
    with pytest.raises(UnsafeTestDatabaseError, match="'montra'"):
        check_connection(fake_connection("montra", "montra_test_database_marker"))


def test_database_without_marker_table_is_refused() -> None:
    with pytest.raises(UnsafeTestDatabaseError, match="montra_test_database_marker"):
        check_connection(fake_connection("montra_test", None))


def test_marked_test_database_is_accepted() -> None:
    check_connection(fake_connection("montra_test", "montra_test_database_marker"))
