"""Tests for GET /api/v1/metrics/series with a mocked database session.

The mock returns prepared rows for each query in order; the SQL itself is tested in
test_metric_series_queries.py and against a real server in tests/integration/.
"""

import re
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import OperationalError

from app.main import app
from app.metric_series.router import utc_now

client = TestClient(app)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
START = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
URL = "/api/v1/metrics/series"


@pytest.fixture(autouse=True)
def fixed_clock() -> Iterator[None]:
    app.dependency_overrides[utc_now] = lambda: NOW
    yield
    app.dependency_overrides.pop(utc_now, None)


class Row:
    """Stands in for a SQLAlchemy Row: attribute access plus ._mapping."""

    def __init__(self, **values: object) -> None:
        self._mapping = values
        self.__dict__.update(values)


def result(rows: list[Row] | Row) -> MagicMock:
    mock = MagicMock()
    mock.all.return_value = rows
    mock.one.return_value = rows
    return mock


def iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def params(start: datetime = START, end: datetime | None = None, metrics=("cpu_usage_percent",), **extra) -> dict:
    end = end or start + timedelta(minutes=15)
    return {"hostname": "web-01", "metric": list(metrics), "start": iso(start), "end": iso(end), **extra}


def at(seconds: float) -> datetime:
    return START + timedelta(seconds=seconds)


def raw_row(snapshot_id: int, seconds: float, **values: object) -> Row:
    return Row(snapshot_id=snapshot_id, timestamp=at(seconds), **values)


def executed_sql(db_session: MagicMock, call: int) -> str:
    statement = db_session.execute.call_args_list[call].args[0]
    text = str(statement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
    return re.sub(r"\s+", " ", text)


def assert_nothing_written(db_session: MagicMock) -> None:
    for method in ("add", "add_all", "delete", "merge", "flush", "commit"):
        getattr(db_session, method).assert_not_called()


# --- Raw ----------------------------------------------------------------------------


def test_raw_series_returns_actual_snapshots(db_session: MagicMock) -> None:
    rows = [raw_row(1, 0, cpu_usage_percent=42.1), raw_row(2, 6.000001, cpu_usage_percent=None)]
    db_session.execute.return_value = result(rows)

    response = client.get(URL, params=params(end=at(12)))

    assert response.status_code == 200
    body = response.json()
    assert body["resolution"] == "raw"
    assert body["bucket_seconds"] is None
    assert body["points"] == [
        {"timestamp": "2026-12-19T10:00:00Z", "snapshot_id": 1, "values": {"cpu_usage_percent": 42.1}},
        # Microseconds are kept; a missing value stays null, never 0.
        {"timestamp": "2026-12-19T10:00:06.000001Z", "snapshot_id": 2, "values": {"cpu_usage_percent": None}},
    ]
    assert body["samples"] == 2
    assert body["expected_samples"] == 2
    assert body["expected_interval_seconds"] == 6.0
    assert body["metrics"] == [{"name": "cpu_usage_percent", "unit": "%", "derived": False, "available": 1}]
    assert body["gaps"] == []
    assert body["gap_count"] == 0
    assert_nothing_written(db_session)


def test_raw_query_reads_one_more_row_than_max_points(db_session: MagicMock) -> None:
    db_session.execute.return_value = result([raw_row(1, 0, cpu_usage_percent=1.0)])

    client.get(URL, params=params(max_points=200))

    assert executed_sql(db_session, 0).endswith("LIMIT 201")


def test_raw_series_lists_edge_and_interior_gaps(db_session: MagicMock) -> None:
    rows = [raw_row(1, 30, cpu_usage_percent=1.0), raw_row(2, 36, cpu_usage_percent=1.0),
            raw_row(3, 60, cpu_usage_percent=1.0)]
    db_session.execute.return_value = result(rows)

    body = client.get(URL, params=params(end=at(120))).json()

    assert body["gaps"] == [
        {"start": "2026-12-19T10:00:00Z", "end": "2026-12-19T10:00:30Z", "seconds": 30.0},
        {"start": "2026-12-19T10:00:36Z", "end": "2026-12-19T10:01:00Z", "seconds": 24.0},
        {"start": "2026-12-19T10:01:00Z", "end": "2026-12-19T10:02:00Z", "seconds": 60.0},
    ]
    assert body["gap_count"] == 3
    assert body["total_gap_seconds"] == 114.0
    assert body["gaps_truncated"] is False


def test_derived_metric_is_null_when_a_source_is_missing(db_session: MagicMock) -> None:
    # The SQL sum is NULL when either source is NULL; the API passes that through.
    db_session.execute.return_value = result([raw_row(1, 0, disk_iops=6.0), raw_row(2, 6, disk_iops=None)])

    body = client.get(URL, params=params(end=at(12), metrics=["disk_iops"])).json()

    assert [p["values"]["disk_iops"] for p in body["points"]] == [6.0, None]
    assert body["metrics"] == [{"name": "disk_iops", "unit": "IOPS", "derived": True, "available": 1}]
    assert body["samples"] == 2


def test_known_host_with_empty_window_returns_one_whole_window_gap(db_session: MagicMock) -> None:
    db_session.execute.return_value = result([])
    db_session.scalar.return_value = 7  # the host has snapshots elsewhere

    response = client.get(URL, params=params(end=at(10)))

    assert response.status_code == 200
    body = response.json()
    assert body["points"] == []
    assert body["samples"] == 0
    assert body["expected_samples"] == 1
    # Shorter than the 18 s gap limit, but an empty window is always one gap.
    assert body["gaps"] == [{"start": "2026-12-19T10:00:00Z", "end": "2026-12-19T10:00:10Z", "seconds": 10.0}]


def test_unknown_host_returns_404(db_session: MagicMock) -> None:
    db_session.execute.return_value = result([])
    db_session.scalar.return_value = None

    response = client.get(URL, params=params())

    assert response.status_code == 404
    assert response.json() == {"detail": "No metric snapshots found for host 'web-01'."}


def test_host_is_only_looked_up_when_the_window_is_empty(db_session: MagicMock) -> None:
    db_session.execute.return_value = result([raw_row(1, 0, cpu_usage_percent=1.0)])

    client.get(URL, params=params())

    db_session.scalar.assert_not_called()


def test_times_are_returned_in_utc_whatever_offset_was_sent(db_session: MagicMock) -> None:
    singapore = timezone(timedelta(hours=8))
    db_session.execute.return_value = result([
        Row(snapshot_id=1, timestamp=START.astimezone(singapore), cpu_usage_percent=1.0)
    ])

    body = client.get(URL, params=params(start=START.astimezone(singapore))).json()

    assert body["start"] == "2026-12-19T10:00:00Z"
    assert body["points"][0]["timestamp"] == "2026-12-19T10:00:00Z"


def test_series_reads_in_a_read_only_repeatable_read_transaction(db_session: MagicMock) -> None:
    db_session.execute.return_value = result([raw_row(1, 0, cpu_usage_percent=1.0)])

    client.get(URL, params=params())

    db_session.connection.assert_called_once_with(
        execution_options={"isolation_level": "REPEATABLE READ", "postgresql_readonly": True}
    )


# --- Bucketed -----------------------------------------------------------------------


def bucket_row(start_s: float, end_s: float, samples: int, **stats: object) -> Row:
    return Row(bucket_start=at(start_s), bucket_end=at(end_s), samples=samples, **stats)


def cpu_stats(avg, low, high, count) -> dict:
    return {"cpu_usage_percent__avg": avg, "cpu_usage_percent__min": low,
            "cpu_usage_percent__max": high, "cpu_usage_percent__count": count}


def test_large_window_is_bucketed_without_trying_raw(db_session: MagicMock) -> None:
    end = START + timedelta(hours=24)
    db_session.execute.side_effect = [
        result([bucket_row(0, 180, 30, **cpu_stats(12.5, 1.0, 90.0, 29)),
                bucket_row(180, 360, 0, **cpu_stats(None, None, None, 0))]),
        result(Row(first=at(1), last=at(170))),
        result([Row(previous=at(100), current=at(130))]),
    ]

    response = client.get(URL, params=params(end=end))

    assert response.status_code == 200
    body = response.json()
    assert "generate_series" in executed_sql(db_session, 0)  # no raw query first
    assert body["resolution"] == "bucketed"
    assert body["bucket_seconds"] == 180
    assert body["points"] == [
        {"start": "2026-12-19T10:00:00Z", "end": "2026-12-19T10:03:00Z", "samples": 30,
         "values": {"cpu_usage_percent": {"avg": 12.5, "min": 1.0, "max": 90.0, "count": 29}}},
        {"start": "2026-12-19T10:03:00Z", "end": "2026-12-19T10:06:00Z", "samples": 0,
         "values": {"cpu_usage_percent": {"avg": None, "min": None, "max": None, "count": 0}}},
    ]
    # samples counts every snapshot; available counts only the non-null values.
    assert body["samples"] == 30
    assert body["metrics"][0]["available"] == 29
    assert body["expected_samples"] == 14400
    # Interior gap from SQL plus the edge gap after the last sample.
    assert [(g["start"], g["end"]) for g in body["gaps"]] == [
        ("2026-12-19T10:01:40Z", "2026-12-19T10:02:10Z"),
        ("2026-12-19T10:02:50Z", "2026-12-20T10:00:00Z"),
    ]
    assert "make_interval(secs => 18.0)" in executed_sql(db_session, 2)
    assert_nothing_written(db_session)


def test_raw_overflow_falls_back_to_buckets(db_session: MagicMock) -> None:
    # 50 min at 6 s is exactly 500 expected samples, so raw is tried; the agent sent more.
    end = at(3000)
    db_session.execute.side_effect = [
        result([raw_row(i + 1, i * 5, cpu_usage_percent=1.0) for i in range(501)]),
        result([bucket_row(0, 10, 2, **cpu_stats(1.0, 1.0, 1.0, 2))]),
        result(Row(first=at(0), last=at(2500))),
        result([]),
    ]

    body = client.get(URL, params=params(end=end)).json()

    assert executed_sql(db_session, 0).endswith("LIMIT 501")
    assert body["resolution"] == "bucketed"
    assert body["bucket_seconds"] == 10


def test_exactly_max_points_rows_stay_raw(db_session: MagicMock) -> None:
    db_session.execute.return_value = result([raw_row(i + 1, i * 6, cpu_usage_percent=1.0) for i in range(500)])

    body = client.get(URL, params=params(end=at(3000))).json()

    assert body["resolution"] == "raw"
    assert len(body["points"]) == 500
    assert db_session.execute.call_count == 1


def test_integer_averages_arrive_as_decimal_and_are_returned_as_numbers(db_session: MagicMock) -> None:
    db_session.execute.side_effect = [
        result([bucket_row(0, 180, 2, logical_cores__avg=Decimal("4.0000000000000000"),
                           logical_cores__min=4, logical_cores__max=4, logical_cores__count=2)]),
        result(Row(first=at(0), last=at(6))),
        result([]),
    ]

    body = client.get(URL, params=params(end=START + timedelta(hours=24), metrics=["logical_cores"])).json()

    assert body["points"][0]["values"]["logical_cores"] == {"avg": 4.0, "min": 4.0, "max": 4.0, "count": 2}


def test_bucketed_empty_window_checks_host_and_skips_gap_queries(db_session: MagicMock) -> None:
    db_session.execute.return_value = result([bucket_row(0, 180, 0, **cpu_stats(None, None, None, 0))])
    db_session.scalar.return_value = 7

    body = client.get(URL, params=params(end=START + timedelta(hours=24))).json()

    assert db_session.execute.call_count == 1
    assert body["samples"] == 0
    assert body["gaps"] == [{"start": "2026-12-19T10:00:00Z", "end": "2026-12-20T10:00:00Z", "seconds": 86400.0}]


def test_bucketed_unknown_host_returns_404(db_session: MagicMock) -> None:
    db_session.execute.return_value = result([bucket_row(0, 180, 0, **cpu_stats(None, None, None, 0))])
    db_session.scalar.return_value = None

    assert client.get(URL, params=params(end=START + timedelta(hours=24))).status_code == 404


def test_more_than_500_gaps_lists_the_largest_in_order(db_session: MagicMock) -> None:
    # 600 interior gaps of 20 s, except gap 550 which is 50 s long.
    pairs = [Row(previous=at(i * 100), current=at(i * 100 + (50 if i == 550 else 20))) for i in range(600)]
    db_session.execute.side_effect = [
        result([bucket_row(0, 180, 1200, **cpu_stats(1.0, 1.0, 1.0, 1200))]),
        result(Row(first=at(0), last=at(86399.999))),
        result(pairs),
    ]

    body = client.get(URL, params=params(end=START + timedelta(hours=24))).json()

    assert body["gap_count"] == 600
    assert body["total_gap_seconds"] == 599 * 20 + 50
    assert body["gaps_truncated"] is True
    assert len(body["gaps"]) == 500
    starts = [g["start"] for g in body["gaps"]]
    assert starts == sorted(starts)
    # The 50 s gap (late in the window) is kept; ties at 20 s keep the earliest.
    assert iso(at(55000)) in starts
    assert starts[0] == iso(at(0))
    assert iso(at(59900)) not in starts


# --- Validation ---------------------------------------------------------------------


def detail(response) -> str:
    return response.json()["detail"]


@pytest.mark.parametrize("missing", ["hostname", "metric", "start", "end"])
def test_required_parameters(db_session: MagicMock, missing: str) -> None:
    query = params()
    del query[missing]

    assert client.get(URL, params=query).status_code == 422


def test_empty_hostname_is_rejected(db_session: MagicMock) -> None:
    assert client.get(URL, params={**params(), "hostname": ""}).status_code == 422


def test_unknown_metric_is_rejected_with_supported_list(db_session: MagicMock) -> None:
    response = client.get(URL, params=params(metrics=["cpu_pct"]))

    assert response.status_code == 422
    assert detail(response).startswith("Unknown metric 'cpu_pct'. Supported: cpu_usage_percent, ")


@pytest.mark.parametrize("metrics", [["network_bytes_sent"], ["network_interfaces"], ["hostname"], [""]])
def test_non_catalog_columns_are_rejected(db_session: MagicMock, metrics: list[str]) -> None:
    assert client.get(URL, params=params(metrics=metrics)).status_code == 422


def test_duplicate_metric_is_rejected(db_session: MagicMock) -> None:
    response = client.get(URL, params=params(metrics=["load_1", "load_1"]))

    assert response.status_code == 422
    assert detail(response) == "Metric 'load_1' is requested more than once."


def test_at_most_eight_metrics(db_session: MagicMock) -> None:
    names = ["cpu_usage_percent", "cpu_user_percent", "cpu_system_percent", "cpu_iowait_percent",
             "cpu_steal_percent", "load_1", "load_5", "load_15", "logical_cores"]
    db_session.execute.return_value = result([])
    db_session.scalar.return_value = 1

    assert client.get(URL, params=params(metrics=names[:8])).status_code == 200
    response = client.get(URL, params=params(metrics=names))
    assert response.status_code == 422
    assert detail(response) == "At most 8 metrics per request."


@pytest.mark.parametrize("field", ["start", "end"])
def test_timestamps_without_timezone_are_rejected(db_session: MagicMock, field: str) -> None:
    query = params()
    query[field] = query[field].removesuffix("Z")

    response = client.get(URL, params=query)

    assert response.status_code == 422
    assert detail(response) == f"{field} must include a timezone, e.g. 2026-12-19T03:00:00Z"


def test_malformed_timestamp_is_rejected(db_session: MagicMock) -> None:
    assert client.get(URL, params={**params(), "start": "yesterday"}).status_code == 422


@pytest.mark.parametrize("end", [START, START - timedelta(microseconds=1)])
def test_empty_or_reversed_window_is_rejected(db_session: MagicMock, end: datetime) -> None:
    response = client.get(URL, params=params(end=end))

    assert response.status_code == 422
    assert detail(response) == "start must be before end."


def test_window_of_exactly_seven_days_is_accepted_and_one_microsecond_more_is_not(db_session: MagicMock) -> None:
    db_session.execute.return_value = result([])
    db_session.scalar.return_value = 1
    start = NOW - timedelta(days=8)

    assert client.get(URL, params=params(start=start, end=start + timedelta(days=7))).status_code == 200
    response = client.get(URL, params=params(start=start, end=start + timedelta(days=7, microseconds=1)))
    assert response.status_code == 422
    assert detail(response) == "The window can be at most 7 days."


def test_end_within_clock_skew_is_accepted_and_beyond_is_not(db_session: MagicMock) -> None:
    db_session.execute.return_value = result([])
    db_session.scalar.return_value = 1
    start = NOW - timedelta(minutes=15)

    assert client.get(URL, params=params(start=start, end=NOW + timedelta(seconds=60))).status_code == 200
    response = client.get(URL, params=params(start=start, end=NOW + timedelta(seconds=60, microseconds=1)))
    assert response.status_code == 422
    assert detail(response) == "end cannot be in the future."


@pytest.mark.parametrize(("value", "status"), [(9, 422), (10, 200), (2000, 200), (2001, 422), ("many", 422)])
def test_max_points_range(db_session: MagicMock, value: object, status: int) -> None:
    db_session.execute.return_value = result([])
    db_session.scalar.return_value = 1

    assert client.get(URL, params=params(max_points=value)).status_code == status


def test_invalid_request_never_queries(db_session: MagicMock) -> None:
    client.get(URL, params=params(metrics=["nope"]))

    db_session.execute.assert_not_called()


# --- Database errors ----------------------------------------------------------------


def test_database_error_returns_generic_500(db_session: MagicMock) -> None:
    db_session.execute.side_effect = OperationalError("SELECT secret FROM metric_snapshots", {}, Exception("boom"))

    response = client.get(URL, params=params())

    assert response.status_code == 500
    assert response.json() == {"detail": "Could not load the metric series."}


def test_connection_error_returns_generic_500(db_session: MagicMock) -> None:
    db_session.connection.side_effect = OperationalError("connect", {}, Exception("refused"))

    response = client.get(URL, params=params())

    assert response.status_code == 500
    assert response.json() == {"detail": "Could not load the metric series."}
