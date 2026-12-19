import copy
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Select
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import OperationalError

from app.main import app
from app.metrics import snapshots_in_window_query
from app.models import MetricSnapshotRecord

client = TestClient(app)

METRICS_URL = "/api/v1/metrics"

# Every test in this file uses a mocked database session (see conftest.py),
# so no PostgreSQL server is needed and no real data is touched.
pytestmark = pytest.mark.usefixtures("db_session")

# A snapshot from an agent before Phase 1: none of the optional investigation metrics.
# It must keep being accepted, so older agents continue to work.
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


# The optional metrics a current agent adds to each section.
NEW_FIELDS = {
    "cpu": {
        "load_1": 1.25,
        "load_5": 0.9,
        "load_15": 0.5,
        "user_percent": 5.1,
        "system_percent": 2.0,
        "iowait_percent": 0.3,
        "steal_percent": 0.0,
    },
    "memory": {
        "swap_total_gb": 2.0,
        "swap_used_gb": 0.25,
        "swap_usage_percent": 12.5,
        "swap_in_mb_s": 0.0,
        "swap_out_mb_s": 0.004,
    },
    "disk": {
        "device": "sdd",
        "read_mb_s": 1.5,
        "write_mb_s": 0.25,
        "read_iops": 12.0,
        "write_iops": 3.5,
        "inodes_total": 67108864,
        "inodes_used": 120875,
        "inodes_usage_percent": 0.18,
    },
    "network": {
        "interfaces": [
            {"name": "eth0", "errors_in": 0, "errors_out": 0, "drops_in": 3, "drops_out": 0},
        ],
    },
}

# The same metrics as stored columns (agent field -> database column).
NEW_COLUMNS = {
    "load_1": 1.25,
    "load_5": 0.9,
    "load_15": 0.5,
    "cpu_user_percent": 5.1,
    "cpu_system_percent": 2.0,
    "cpu_iowait_percent": 0.3,
    "cpu_steal_percent": 0.0,
    "swap_total_gb": 2.0,
    "swap_used_gb": 0.25,
    "swap_usage_percent": 12.5,
    "swap_in_mb_s": 0.0,
    "swap_out_mb_s": 0.004,
    "disk_device": "sdd",
    "disk_read_mb_s": 1.5,
    "disk_write_mb_s": 0.25,
    "disk_read_iops": 12.0,
    "disk_write_iops": 3.5,
    "disk_inodes_total": 67108864,
    "disk_inodes_used": 120875,
    "disk_inodes_usage_percent": 0.18,
    "network_interfaces": [
        {"name": "eth0", "errors_in": 0, "errors_out": 0, "drops_in": 3, "drops_out": 0},
    ],
}

# What an old row (all new columns NULL) returns for the new fields in each section.
NULL_NEW_FIELDS = {
    section: {field: None for field in fields} for section, fields in NEW_FIELDS.items()
}


def make_full_snapshot() -> dict:
    """A snapshot from a current agent, with every optional metric present."""
    snapshot = make_snapshot()
    for section, fields in copy.deepcopy(NEW_FIELDS).items():
        snapshot[section].update(fields)
    return snapshot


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
    client.post(METRICS_URL, json=make_full_snapshot())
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
        **NEW_COLUMNS,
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


# --- Retrieval: shared helpers -------------------------------------------------

LATEST_URL = "/api/v1/metrics/latest"
HISTORY_URL = "/api/v1/metrics/history"


def make_record(
    record_id: int, minute: int, hostname: str = "montra-dev", **overrides: object
) -> MetricSnapshotRecord:
    """A stored row as PostgreSQL would return it (timestamp at 03:<minute>:00 UTC)."""
    values = {
        "id": record_id,
        "timestamp": datetime(2026, 12, 18, 3, minute, 0, tzinfo=timezone.utc),
        "hostname": hostname,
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
    values.update(overrides)
    return MetricSnapshotRecord(**values)


def compiled(statement: Select) -> str:
    """A SQLAlchemy statement as PostgreSQL text with values inlined."""
    return str(statement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))


def executed_sql(db_session: MagicMock) -> str:
    """The SQL the endpoint sent to session.scalars(), as PostgreSQL text with values inlined."""
    db_session.scalars.assert_called_once()
    return compiled(db_session.scalars.call_args.args[0])


ORDER_NEWEST_FIRST = "ORDER BY metric_snapshots.timestamp DESC, metric_snapshots.id DESC"


# --- GET /api/v1/metrics/latest ---------------------------------------------


def test_latest_returns_nested_snapshot(db_session: MagicMock) -> None:
    db_session.scalars.return_value.first.return_value = make_record(9, 43)

    response = client.get(LATEST_URL)

    assert response.status_code == 200
    assert response.json() == {
        "id": 9,
        "timestamp": "2026-12-18T03:43:00Z",
        "system": {"hostname": "montra-dev", "os": "Linux 6.8.0-45-generic"},
        # A row stored before Phase 1 (or by an older agent): new metrics come back as null.
        "cpu": {"usage_percent": 7.5, "logical_cores": 8, "physical_cores": 4, **NULL_NEW_FIELDS["cpu"]},
        "memory": {
            "total_gb": 15.5,
            "used_gb": 3.21,
            "available_gb": 11.87,
            "usage_percent": 23.4,
            **NULL_NEW_FIELDS["memory"],
        },
        "disk": {
            "path": "/",
            "total_gb": 1006.85,
            "used_gb": 12.4,
            "free_gb": 943.2,
            "usage_percent": 1.3,
            **NULL_NEW_FIELDS["disk"],
        },
        "network": {
            "bytes_sent": 48213004,
            "bytes_received": 913552210,
            "elapsed_seconds": 6.004,
            "upload_mb_s": 0.0123,
            "download_mb_s": 1.874,
            **NULL_NEW_FIELDS["network"],
        },
    }


def test_latest_returns_new_metrics_from_a_full_row(db_session: MagicMock) -> None:
    db_session.scalars.return_value.first.return_value = make_record(9, 43, **NEW_COLUMNS)

    body = client.get(LATEST_URL).json()

    for section, fields in NEW_FIELDS.items():
        for field, value in fields.items():
            assert body[section][field] == value, f"{section}.{field}"


def test_latest_returns_null_fields_as_null(db_session: MagicMock) -> None:
    db_session.scalars.return_value.first.return_value = make_record(
        1, 0, physical_cores=None, elapsed_seconds=None, upload_mb_s=None, download_mb_s=None
    )

    body = client.get(LATEST_URL).json()

    assert body["cpu"]["physical_cores"] is None
    assert body["network"]["elapsed_seconds"] is None
    assert body["network"]["upload_mb_s"] is None
    assert body["network"]["download_mb_s"] is None


def test_latest_reports_timestamp_in_utc(db_session: MagicMock) -> None:
    # A database session set to another timezone returns e.g. +08:00; the API still says UTC.
    kuala_lumpur = timezone(timedelta(hours=8))
    db_session.scalars.return_value.first.return_value = make_record(
        1, 0, timestamp=datetime(2026, 12, 18, 11, 43, 0, tzinfo=kuala_lumpur)
    )

    assert client.get(LATEST_URL).json()["timestamp"] == "2026-12-18T03:43:00Z"


def test_latest_returns_404_when_no_snapshots(db_session: MagicMock) -> None:
    db_session.scalars.return_value.first.return_value = None

    response = client.get(LATEST_URL)

    assert response.status_code == 404
    assert response.json() == {"detail": "No metric snapshots found."}


def test_latest_query_takes_newest_single_row(db_session: MagicMock) -> None:
    db_session.scalars.return_value.first.return_value = None

    client.get(LATEST_URL)
    sql = executed_sql(db_session)

    assert ORDER_NEWEST_FIRST in sql
    assert "LIMIT 1" in sql
    assert "WHERE" not in sql


def test_latest_filters_by_hostname(db_session: MagicMock) -> None:
    db_session.scalars.return_value.first.return_value = make_record(3, 10, hostname="web-01")

    response = client.get(LATEST_URL, params={"hostname": "web-01"})

    assert response.status_code == 200
    assert response.json()["system"]["hostname"] == "web-01"
    assert "WHERE metric_snapshots.hostname = 'web-01'" in executed_sql(db_session)


def test_latest_returns_404_for_unknown_hostname(db_session: MagicMock) -> None:
    db_session.scalars.return_value.first.return_value = None

    response = client.get(LATEST_URL, params={"hostname": "no-such-host"})

    assert response.status_code == 404
    assert "WHERE metric_snapshots.hostname = 'no-such-host'" in executed_sql(db_session)


# --- GET /api/v1/metrics/history --------------------------------------------


def test_history_returns_snapshots_oldest_first(db_session: MagicMock) -> None:
    # The database returns newest first (ORDER BY ... DESC); the API must reverse it.
    db_session.scalars.return_value.all.return_value = [
        make_record(3, 30),
        make_record(2, 20),
        make_record(1, 10),
    ]

    response = client.get(HISTORY_URL)

    assert response.status_code == 200
    body = response.json()
    assert [snapshot["id"] for snapshot in body] == [1, 2, 3]
    assert [snapshot["timestamp"] for snapshot in body] == [
        "2026-12-18T03:10:00Z",
        "2026-12-18T03:20:00Z",
        "2026-12-18T03:30:00Z",
    ]
    # Each item has the full nested structure.
    assert set(body[0]) == {"id", "timestamp", "system", "cpu", "memory", "disk", "network"}


def test_history_uses_default_limit_of_100(db_session: MagicMock) -> None:
    db_session.scalars.return_value.all.return_value = []

    client.get(HISTORY_URL)
    sql = executed_sql(db_session)

    assert ORDER_NEWEST_FIRST in sql
    assert "LIMIT 100" in sql
    assert "WHERE" not in sql


def test_history_uses_requested_limit(db_session: MagicMock) -> None:
    db_session.scalars.return_value.all.return_value = []

    client.get(HISTORY_URL, params={"limit": 5})

    assert "LIMIT 5" in executed_sql(db_session)


@pytest.mark.parametrize("limit", [1, 1000])
def test_history_accepts_limit_boundaries(db_session: MagicMock, limit: int) -> None:
    db_session.scalars.return_value.all.return_value = []

    response = client.get(HISTORY_URL, params={"limit": limit})

    assert response.status_code == 200
    assert f"LIMIT {limit}" in executed_sql(db_session)


@pytest.mark.parametrize("limit", ["0", "-1", "1001", "abc", "2.5"])
def test_history_rejects_invalid_limit(db_session: MagicMock, limit: str) -> None:
    response = client.get(HISTORY_URL, params={"limit": limit})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", "limit"]
    db_session.scalars.assert_not_called()


def test_history_returns_empty_list_when_no_snapshots(db_session: MagicMock) -> None:
    db_session.scalars.return_value.all.return_value = []

    response = client.get(HISTORY_URL)

    assert response.status_code == 200
    assert response.json() == []


def test_history_filters_by_hostname(db_session: MagicMock) -> None:
    db_session.scalars.return_value.all.return_value = [
        make_record(5, 20, hostname="web-01"),
        make_record(4, 10, hostname="web-01"),
    ]

    response = client.get(HISTORY_URL, params={"hostname": "web-01", "limit": 50})

    body = response.json()
    assert [snapshot["id"] for snapshot in body] == [4, 5]
    assert {snapshot["system"]["hostname"] for snapshot in body} == {"web-01"}
    sql = executed_sql(db_session)
    assert "WHERE metric_snapshots.hostname = 'web-01'" in sql
    assert ORDER_NEWEST_FIRST in sql
    assert "LIMIT 50" in sql


def test_history_returns_empty_list_for_unknown_hostname(db_session: MagicMock) -> None:
    db_session.scalars.return_value.all.return_value = []

    response = client.get(HISTORY_URL, params={"hostname": "no-such-host"})

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize("url", [LATEST_URL, HISTORY_URL])
def test_empty_hostname_is_rejected(db_session: MagicMock, url: str) -> None:
    response = client.get(url, params={"hostname": ""})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", "hostname"]
    db_session.scalars.assert_not_called()


# --- snapshots_in_window_query (used by investigations) ----------------------

WINDOW_START = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
WINDOW_END = datetime(2026, 12, 19, 10, 15, tzinfo=timezone.utc)


def test_window_query_filters_by_host_and_half_open_time_range() -> None:
    sql = compiled(snapshots_in_window_query("web-01", WINDOW_START, WINDOW_END))

    assert "metric_snapshots.hostname = 'web-01'" in sql
    assert "metric_snapshots.timestamp >= '2026-12-19 10:00:00+00:00'" in sql
    assert "metric_snapshots.timestamp < '2026-12-19 10:15:00+00:00'" in sql
    assert "LIMIT" not in sql


def test_window_query_returns_oldest_first() -> None:
    sql = compiled(snapshots_in_window_query("web-01", WINDOW_START, WINDOW_END))

    assert sql.endswith("ORDER BY metric_snapshots.timestamp ASC, metric_snapshots.id ASC")


def test_window_query_keeps_other_timezones_as_the_same_instant() -> None:
    # 18:00 in UTC+8 is 10:00 UTC; PostgreSQL compares instants, not wall-clock text.
    singapore = timezone(timedelta(hours=8))
    start = datetime(2026, 12, 19, 18, 0, tzinfo=singapore)

    sql = compiled(snapshots_in_window_query("web-01", start, WINDOW_END))

    assert "metric_snapshots.timestamp >= '2026-12-19 18:00:00+08:00'" in sql


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (WINDOW_START.replace(tzinfo=None), WINDOW_END),
        (WINDOW_START, WINDOW_END.replace(tzinfo=None)),
    ],
)
def test_window_query_rejects_naive_datetimes(start: datetime, end: datetime) -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        snapshots_in_window_query("web-01", start, end)


@pytest.mark.parametrize("end", [WINDOW_START, WINDOW_START - timedelta(seconds=1)])
def test_window_query_rejects_empty_or_reversed_window(end: datetime) -> None:
    with pytest.raises(ValueError, match="before end"):
        snapshots_in_window_query("web-01", WINDOW_START, end)


# --- Optional investigation metrics (Phase 1) -------------------------------


def test_old_agent_snapshot_stores_null_for_every_new_metric(db_session: MagicMock) -> None:
    response = client.post(METRICS_URL, json=make_snapshot())

    assert response.status_code == 202
    record = saved_record(db_session)
    for column in NEW_COLUMNS:
        assert getattr(record, column) is None, column


def test_explicit_null_metrics_stay_null_not_zero(db_session: MagicMock) -> None:
    snapshot = make_full_snapshot()
    snapshot["cpu"]["steal_percent"] = None
    snapshot["memory"]["swap_in_mb_s"] = None
    snapshot["disk"]["inodes_total"] = None
    snapshot["network"]["interfaces"][0]["drops_in"] = None

    assert client.post(METRICS_URL, json=snapshot).status_code == 202

    record = saved_record(db_session)
    assert record.cpu_steal_percent is None
    assert record.swap_in_mb_s is None
    assert record.disk_inodes_total is None
    assert record.network_interfaces[0]["drops_in"] is None


def test_empty_interface_list_is_kept_distinct_from_null(db_session: MagicMock) -> None:
    snapshot = make_full_snapshot()
    snapshot["network"]["interfaces"] = []

    client.post(METRICS_URL, json=snapshot)

    assert saved_record(db_session).network_interfaces == []


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("cpu", "user_percent", 0),
        ("cpu", "user_percent", 100),
        ("cpu", "load_1", 0),
        ("cpu", "load_1", 37.5),  # load can exceed the core count
        ("memory", "swap_usage_percent", 100),
        ("disk", "inodes_total", 0),
        ("disk", "inodes_usage_percent", 0),
    ],
)
def test_new_metric_boundaries_are_accepted(section: str, field: str, value: float) -> None:
    snapshot = make_full_snapshot()
    snapshot[section][field] = value

    assert client.post(METRICS_URL, json=snapshot).status_code == 202


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        # Percentages: 0-100.
        ("cpu", "user_percent", -0.1),
        ("cpu", "system_percent", 100.1),
        ("cpu", "iowait_percent", 150),
        ("cpu", "steal_percent", -1),
        ("memory", "swap_usage_percent", 100.5),
        ("disk", "inodes_usage_percent", -5),
        # Load, sizes, throughput and IOPS: non-negative.
        ("cpu", "load_1", -0.01),
        ("cpu", "load_15", -1),
        ("memory", "swap_total_gb", -1),
        ("memory", "swap_in_mb_s", -0.5),
        ("disk", "read_mb_s", -1),
        ("disk", "write_iops", -3),
        # Inode counts: non-negative integers.
        ("disk", "inodes_total", -1),
        ("disk", "inodes_used", 1.5),
        ("disk", "inodes_used", "many"),
        # Device name: not empty.
        ("disk", "device", ""),
    ],
)
def test_out_of_range_new_metrics_are_rejected(
    db_session: MagicMock, section: str, field: str, value: object
) -> None:
    snapshot = make_full_snapshot()
    snapshot[section][field] = value

    response = client.post(METRICS_URL, json=snapshot)

    assert response.status_code == 422
    db_session.add.assert_not_called()


@pytest.mark.parametrize(
    "interface",
    [
        {"name": "eth0", "errors_in": -1},
        {"name": "eth0", "drops_out": 2.5},
        {"name": ""},
        {"errors_in": 0},
    ],
)
def test_invalid_interface_entries_are_rejected(interface: dict) -> None:
    snapshot = make_full_snapshot()
    snapshot["network"]["interfaces"] = [interface]

    assert client.post(METRICS_URL, json=snapshot).status_code == 422


def test_too_many_interfaces_are_rejected() -> None:
    snapshot = make_full_snapshot()
    snapshot["network"]["interfaces"] = [{"name": f"eth{i}"} for i in range(33)]

    assert client.post(METRICS_URL, json=snapshot).status_code == 422


def test_network_interfaces_column_stores_none_as_sql_null() -> None:
    # Without none_as_null, SQLAlchemy would write the JSON value null instead of SQL NULL.
    column_type = MetricSnapshotRecord.__table__.columns["network_interfaces"].type
    assert column_type.none_as_null is True


# --- Precision: small non-zero swap use must survive storage and the API ---------------

SMALL_SWAP_GB = 495_616 / 1024**3  # 484 KiB, sent unrounded by the agent
SMALL_SWAP_PERCENT = 495_616 / (2 * 1024**3) * 100  # 0.0230789…%


def test_small_swap_values_are_stored_unrounded(db_session: MagicMock) -> None:
    snapshot = make_full_snapshot()
    snapshot["memory"].update(swap_used_gb=SMALL_SWAP_GB, swap_usage_percent=SMALL_SWAP_PERCENT)

    assert client.post(METRICS_URL, json=snapshot).status_code == 202
    record = saved_record(db_session)

    # Columns are double precision (migration 0004), so the exact float is what gets inserted.
    assert MetricSnapshotRecord.__table__.c.swap_used_gb.type.__class__.__name__ in ("Float", "Double")
    assert record.swap_used_gb == SMALL_SWAP_GB > 0
    assert record.swap_usage_percent == SMALL_SWAP_PERCENT > 0


def test_small_swap_values_are_served_unrounded(db_session: MagicMock) -> None:
    columns = {**NEW_COLUMNS, "swap_used_gb": SMALL_SWAP_GB, "swap_usage_percent": SMALL_SWAP_PERCENT}
    db_session.scalars.return_value.first.return_value = make_record(9, 43, **columns)

    memory = client.get(LATEST_URL).json()["memory"]

    assert memory["swap_used_gb"] == SMALL_SWAP_GB > 0
    assert memory["swap_usage_percent"] == SMALL_SWAP_PERCENT > 0
