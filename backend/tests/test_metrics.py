import copy
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.main import app
from app.models import MetricSnapshotRecord

client = TestClient(app)

METRICS_URL = "/api/v1/metrics"

# Every test in this file uses a mocked database session (see conftest.py),
# so no PostgreSQL server is needed and no real data is touched.
pytestmark = pytest.mark.usefixtures("db_session")

# A snapshot shaped like the one the agent's collect_snapshot() produces.
VALID_SNAPSHOT = {
    "timestamp": "2026-12-17 14:03:28",
    "system": {"hostname": "montra-dev", "os": "Linux 6.8.0-45-generic"},
    "cpu": {"usage_percent": 7.5, "logical_cores": 8, "physical_cores": 4},
    "memory": {"total_gb": 15.5, "used_gb": 3.21, "available_gb": 11.87, "usage_percent": 23.4},
    "disk": {"path": "/", "total_gb": 1006.85, "used_gb": 12.4, "free_gb": 943.2, "usage_percent": 1.3},
    "network": {
        "bytes_sent": 48213004,
        "bytes_received": 913552210,
        "elapsed_seconds": 6.004,
        "upload_mb_s": 0.0123,
        "download_mb_s": 1.874,
    },
}


def make_snapshot() -> dict:
    """Return a fresh copy so a test can change it without affecting other tests."""
    return copy.deepcopy(VALID_SNAPSHOT)


def test_valid_snapshot_is_accepted() -> None:
    response = client.post(METRICS_URL, json=make_snapshot())

    assert response.status_code == 202
    assert response.json() == {"status": "accepted", "hostname": "montra-dev"}


def test_null_physical_cores_and_throughput_are_accepted() -> None:
    # Matches the agent's first snapshot on a VM that can't report physical cores.
    snapshot = make_snapshot()
    snapshot["cpu"]["physical_cores"] = None
    snapshot["network"]["elapsed_seconds"] = None
    snapshot["network"]["upload_mb_s"] = None
    snapshot["network"]["download_mb_s"] = None

    response = client.post(METRICS_URL, json=snapshot)

    assert response.status_code == 202
    assert response.json() == {"status": "accepted", "hostname": "montra-dev"}


def test_missing_section_is_rejected() -> None:
    snapshot = make_snapshot()
    del snapshot["memory"]

    response = client.post(METRICS_URL, json=snapshot)

    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["type"] == "missing"
    assert error["loc"] == ["body", "memory"]


def test_missing_nested_field_is_rejected() -> None:
    snapshot = make_snapshot()
    del snapshot["system"]["hostname"]

    response = client.post(METRICS_URL, json=snapshot)

    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["type"] == "missing"
    assert error["loc"] == ["body", "system", "hostname"]


def test_null_in_required_field_is_rejected() -> None:
    # Only the nullable fields may be null; logical_cores must be a number.
    snapshot = make_snapshot()
    snapshot["cpu"]["logical_cores"] = None

    response = client.post(METRICS_URL, json=snapshot)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "cpu", "logical_cores"]


def test_wrong_type_is_rejected() -> None:
    snapshot = make_snapshot()
    snapshot["memory"]["usage_percent"] = "high"

    response = client.post(METRICS_URL, json=snapshot)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "memory", "usage_percent"]


def test_empty_body_is_rejected() -> None:
    response = client.post(METRICS_URL, json={})

    assert response.status_code == 422


# --- Persistence -----------------------------------------------------------


def saved_record(db_session: MagicMock) -> MetricSnapshotRecord:
    """Return the record the endpoint passed to session.add()."""
    db_session.add.assert_called_once()
    return db_session.add.call_args.args[0]


def test_valid_snapshot_is_saved_and_committed(db_session: MagicMock) -> None:
    response = client.post(METRICS_URL, json=make_snapshot())

    assert response.status_code == 202
    assert isinstance(saved_record(db_session), MetricSnapshotRecord)
    db_session.commit.assert_called_once()
    db_session.rollback.assert_not_called()


def test_all_nested_fields_are_mapped_to_columns(db_session: MagicMock) -> None:
    client.post(METRICS_URL, json=make_snapshot())
    record = saved_record(db_session)

    expected = {
        "timestamp": datetime(2026, 12, 17, 14, 3, 28, tzinfo=timezone.utc),
        "hostname": "montra-dev",
        "os": "Linux 6.8.0-45-generic",
        "cpu_usage_percent": 7.5,
        "logical_cores": 8,
        "physical_cores": 4,
        "memory_total_gb": 15.5,
        "memory_used_gb": 3.21,
        "memory_available_gb": 11.87,
        "memory_usage_percent": 23.4,
        "disk_path": "/",
        "disk_total_gb": 1006.85,
        "disk_used_gb": 12.4,
        "disk_free_gb": 943.2,
        "disk_usage_percent": 1.3,
        "network_bytes_sent": 48213004,
        "network_bytes_received": 913552210,
        "elapsed_seconds": 6.004,
        "upload_mb_s": 0.0123,
        "download_mb_s": 1.874,
    }

    # Guards against a column being added to the model but forgotten in the mapping.
    # id is the only column not mapped: PostgreSQL assigns it on insert.
    table_columns = {column.name for column in MetricSnapshotRecord.__table__.columns}
    assert table_columns - expected.keys() == {"id"}

    for column, value in expected.items():
        assert getattr(record, column) == value, column
    assert record.id is None


def test_null_fields_are_saved_as_none(db_session: MagicMock) -> None:
    snapshot = make_snapshot()
    snapshot["cpu"]["physical_cores"] = None
    snapshot["network"]["elapsed_seconds"] = None
    snapshot["network"]["upload_mb_s"] = None
    snapshot["network"]["download_mb_s"] = None

    client.post(METRICS_URL, json=snapshot)
    record = saved_record(db_session)

    assert record.physical_cores is None
    assert record.elapsed_seconds is None
    assert record.upload_mb_s is None
    assert record.download_mb_s is None


def test_timestamp_without_timezone_is_stored_as_utc(db_session: MagicMock) -> None:
    client.post(METRICS_URL, json=make_snapshot())  # "2026-12-17 14:03:28"

    timestamp = saved_record(db_session).timestamp

    assert timestamp == datetime(2026, 12, 17, 14, 3, 28, tzinfo=timezone.utc)
    assert timestamp.utcoffset() == timedelta(0)


def test_timestamp_with_timezone_keeps_its_offset(db_session: MagicMock) -> None:
    snapshot = make_snapshot()
    snapshot["timestamp"] = "2026-12-17T14:03:28+08:00"

    client.post(METRICS_URL, json=snapshot)
    timestamp = saved_record(db_session).timestamp

    assert timestamp.utcoffset() == timedelta(hours=8)
    # The same moment in time as 06:03:28 UTC.
    assert timestamp == datetime(2026, 12, 17, 6, 3, 28, tzinfo=timezone.utc)


def test_invalid_timestamp_is_rejected(db_session: MagicMock) -> None:
    snapshot = make_snapshot()
    snapshot["timestamp"] = "yesterday"

    response = client.post(METRICS_URL, json=snapshot)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "timestamp"]
    db_session.add.assert_not_called()


def test_invalid_snapshot_is_not_saved(db_session: MagicMock) -> None:
    snapshot = make_snapshot()
    del snapshot["memory"]

    client.post(METRICS_URL, json=snapshot)

    db_session.add.assert_not_called()
    db_session.commit.assert_not_called()


def test_database_failure_rolls_back_and_returns_500(db_session: MagicMock) -> None:
    # The kind of error raised when PostgreSQL is unreachable during commit.
    db_session.commit.side_effect = OperationalError(
        "INSERT INTO metric_snapshots ...", {}, Exception("connection to server failed")
    )

    response = client.post(METRICS_URL, json=make_snapshot())

    assert response.status_code == 500
    db_session.rollback.assert_called_once()
    # Only a generic message: no SQL, table names or driver errors reach the client.
    assert response.json() == {"detail": "Could not save the metric snapshot."}
    assert "metric_snapshots" not in response.text
    assert "connection" not in response.text
