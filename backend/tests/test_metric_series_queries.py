"""Tests for the metric series SQL, compiled to PostgreSQL text (no database needed).

What the SQL does on a real server (bucket alignment, empty buckets, gap pairs) is covered by
the opt-in PostgreSQL tests in tests/integration/.
"""

import re
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import Select
from sqlalchemy.dialects import postgresql

from app.metric_series.catalog import SERIES_METRICS
from app.metric_series.queries import (
    bucketed_series_query,
    host_exists_query,
    interior_gaps_query,
    raw_series_query,
    sample_bounds_query,
)

START = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
END = START + timedelta(hours=24)
CPU = SERIES_METRICS["cpu_usage_percent"]
IOPS = SERIES_METRICS["disk_iops"]

WINDOW = (
    "metric_snapshots.hostname = 'web-01' "
    "AND metric_snapshots.timestamp >= '2026-12-19 10:00:00+00:00' "
    "AND metric_snapshots.timestamp < '2026-12-20 10:00:00+00:00'"
)


def compiled(statement: Select) -> str:
    """PostgreSQL text with values inlined, whitespace collapsed to single spaces."""
    text = str(statement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
    return re.sub(r"\s+", " ", text)


# --- Raw ----------------------------------------------------------------------------


def test_raw_query_selects_only_requested_metrics_in_the_half_open_window() -> None:
    sql = compiled(raw_series_query("web-01", START, END, [CPU, IOPS], limit=501))

    assert sql.startswith(
        "SELECT metric_snapshots.id AS snapshot_id, metric_snapshots.timestamp, "
        "metric_snapshots.cpu_usage_percent AS cpu_usage_percent, "
        "metric_snapshots.disk_read_iops + metric_snapshots.disk_write_iops AS disk_iops FROM metric_snapshots"
    )
    assert WINDOW in sql
    assert "network_interfaces" not in sql
    assert sql.endswith("ORDER BY metric_snapshots.timestamp ASC, metric_snapshots.id ASC LIMIT 501")


def test_raw_query_keeps_other_timezones_as_the_same_instant() -> None:
    singapore = timezone(timedelta(hours=8))
    sql = compiled(raw_series_query("web-01", START.astimezone(singapore), END, [CPU], limit=10))

    assert "metric_snapshots.timestamp >= '2026-12-19 18:00:00+08:00'" in sql


def test_raw_query_keeps_microseconds() -> None:
    start = START + timedelta(microseconds=412817)
    sql = compiled(raw_series_query("web-01", start, END, [CPU], limit=10))

    assert "metric_snapshots.timestamp >= '2026-12-19 10:00:00.412817+00:00'" in sql


@pytest.mark.parametrize(("start", "end"), [(START.replace(tzinfo=None), END), (START, END.replace(tzinfo=None))])
def test_queries_reject_naive_datetimes(start: datetime, end: datetime) -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        raw_series_query("web-01", start, end, [CPU], limit=10)
    with pytest.raises(ValueError, match="timezone-aware"):
        bucketed_series_query("web-01", start, end, [CPU], bucket_seconds=180)


# --- Bucketed -----------------------------------------------------------------------


@pytest.fixture
def bucketed_sql() -> str:
    return compiled(bucketed_series_query("web-01", START, END, [CPU, IOPS], bucket_seconds=180))


def test_buckets_come_from_named_generate_series_excluding_end(bucketed_sql: str) -> None:
    assert (
        "FROM generate_series('2026-12-19 10:00:00+00:00', '2026-12-20 10:00:00+00:00', "
        "make_interval(secs => 180.0)) AS g(bucket_start) "
        "WHERE g.bucket_start < '2026-12-20 10:00:00+00:00'"
    ) in bucketed_sql


def test_snapshots_are_binned_from_the_window_start(bucketed_sql: str) -> None:
    assert (
        "date_bin(make_interval(secs => 180.0), metric_snapshots.timestamp, '2026-12-19 10:00:00+00:00') "
        "AS bucket_start"
    ) in bucketed_sql
    assert f"WHERE {WINDOW} GROUP BY 1" in bucketed_sql


def test_every_bucket_is_kept_by_a_left_join(bucketed_sql: str) -> None:
    assert "FROM buckets LEFT OUTER JOIN agg ON agg.bucket_start = buckets.bucket_start" in bucketed_sql
    assert bucketed_sql.endswith("ORDER BY buckets.bucket_start")


def test_last_bucket_is_cut_off_at_the_window_end(bucketed_sql: str) -> None:
    assert (
        "least(buckets.bucket_start + make_interval(secs => 180.0), '2026-12-20 10:00:00+00:00') AS bucket_end"
    ) in bucketed_sql


def test_bucket_statistics_per_metric(bucketed_sql: str) -> None:
    assert "count(*) AS samples" in bucketed_sql
    for stat in ("avg", "min", "max", "count"):
        assert f"{stat}(metric_snapshots.cpu_usage_percent) AS cpu_usage_percent__{stat}" in bucketed_sql
        # Derived: aggregated per snapshot, so a snapshot missing one source is left out.
        assert (
            f"{stat}(metric_snapshots.disk_read_iops + metric_snapshots.disk_write_iops) AS disk_iops__{stat}"
        ) in bucketed_sql


def test_only_counts_are_coalesced_never_values(bucketed_sql: str) -> None:
    coalesced = re.findall(r"coalesce\((agg\.\w+), 0\)", bucketed_sql)

    assert coalesced == ["agg.samples", "agg.cpu_usage_percent__count", "agg.disk_iops__count"]
    for stat in ("avg", "min", "max"):
        assert f"agg.cpu_usage_percent__{stat}," in bucketed_sql


def test_day_long_buckets_are_exact_seconds_not_calendar_days() -> None:
    sql = compiled(bucketed_series_query("web-01", START, END, [CPU], bucket_seconds=86400))

    assert "make_interval(secs => 86400.0)" in sql
    assert "day" not in sql.lower()


# --- Gaps and existence ---------------------------------------------------------------


def test_interior_gaps_use_lag_over_the_window_in_time_order() -> None:
    sql = compiled(interior_gaps_query("web-01", START, END, 18.0))

    # No id tie-breaker: equal timestamps are 0 s apart in any order, and leaving it out lets
    # PostgreSQL read the (hostname, timestamp) index in order instead of sorting.
    assert "lag(metric_snapshots.timestamp) OVER (ORDER BY metric_snapshots.timestamp) AS previous" in sql
    assert WINDOW in sql
    # Strictly greater: a pause of exactly the limit is not a gap.
    assert "WHERE ordered.current - ordered.previous > make_interval(secs => 18.0)" in sql
    assert sql.endswith("ORDER BY ordered.current")


def test_sample_bounds_query_reads_first_and_last_in_window() -> None:
    sql = compiled(sample_bounds_query("web-01", START, END))

    assert sql.startswith(
        "SELECT min(metric_snapshots.timestamp) AS first, max(metric_snapshots.timestamp) AS last"
    )
    assert WINDOW in sql


def test_host_exists_query_reads_one_row() -> None:
    sql = compiled(host_exists_query("web-01"))

    assert sql == (
        "SELECT metric_snapshots.id FROM metric_snapshots "
        "WHERE metric_snapshots.hostname = 'web-01' LIMIT 1"
    )


def test_no_query_writes() -> None:
    for statement in (
        raw_series_query("web-01", START, END, [CPU], limit=10),
        bucketed_series_query("web-01", START, END, [CPU], bucket_seconds=180),
        interior_gaps_query("web-01", START, END, 18.0),
        sample_bounds_query("web-01", START, END),
        host_exists_query("web-01"),
    ):
        sql = compiled(statement).upper()
        assert not any(word in sql for word in ("INSERT", "UPDATE", "DELETE", "TRUNCATE", "DROP"))
