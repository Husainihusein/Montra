"""SQL for metric series. Every query is read-only and filters one host's half-open window
[start, end), so it is served by the ix_metric_snapshots_hostname_timestamp index.

Only the requested metric columns are selected: the wide per-interface JSONB column is never
read. Bucket and gap lengths are built with make_interval(secs => n) rather than bound as a
Python timedelta: Python normalizes timedelta(seconds=86400) to "1 day", and adding "1 day" to a
timestamptz follows the session time zone's daylight-saving changes, whereas "24:00:00" is
always exactly 24 hours.
"""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import DateTime, Float, Select, func, literal, literal_column, select
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.functions import FunctionElement
from sqlalchemy.types import Interval

from app.metric_series.catalog import SeriesMetric
from app.models import MetricSnapshotRecord as Snapshot


class seconds_interval(FunctionElement):  # noqa: N801 (SQL-function style name)
    """make_interval(secs => n): an interval of exactly n seconds, never a calendar day."""

    type = Interval()
    inherit_cache = True
    name = "make_interval"


@compiles(seconds_interval)
def _compile_seconds_interval(element, compiler, **kw) -> str:
    return f"make_interval(secs => {compiler.process(element.clauses, **kw)})"


def _seconds(value: float) -> seconds_interval:
    # Bound as double precision, the type of make_interval's secs argument.
    return seconds_interval(literal(float(value), Float))


def _instant(value: datetime):
    if value.tzinfo is None:
        raise ValueError("start and end must be timezone-aware datetimes")
    return literal(value, DateTime(timezone=True))


def _in_window(hostname: str, start: datetime, end: datetime):
    return (
        Snapshot.hostname == hostname,
        Snapshot.timestamp >= _instant(start),
        Snapshot.timestamp < _instant(end),
    )


def raw_series_query(
    hostname: str, start: datetime, end: datetime, metrics: Sequence[SeriesMetric], limit: int
) -> Select:
    """One row per snapshot in [start, end), oldest first: snapshot_id, timestamp, then one
    column per metric (labelled with the metric name). `limit` caps the rows read."""
    return (
        select(
            Snapshot.id.label("snapshot_id"),
            Snapshot.timestamp,
            *(metric.expression().label(metric.name) for metric in metrics),
        )
        .where(*_in_window(hostname, start, end))
        .order_by(Snapshot.timestamp.asc(), Snapshot.id.asc())
        .limit(limit)
    )


def stat_column(metric: str, stat: str) -> str:
    """Column name of one statistic in the bucketed query, e.g. cpu_usage_percent__avg."""
    return f"{metric}__{stat}"


def bucketed_series_query(
    hostname: str,
    start: datetime,
    end: datetime,
    metrics: Sequence[SeriesMetric],
    bucket_seconds: int,
) -> Select:
    """Every bucket of the window, oldest first, including buckets with no samples.

    generate_series() lists every bucket start in [start, end); the aggregated snapshots are
    LEFT JOINed onto that list, so an empty bucket still appears, with samples = 0, counts = 0
    and NULL avg/min/max. Both sides use the same origin (start) and step, so date_bin()'s
    bucket starts equal the generated ones exactly. A snapshot exactly on a bucket boundary
    belongs to the later bucket; the last bucket ends at `end` even when it is shorter.

    Columns: bucket_start, bucket_end, samples (all snapshots in the bucket), then for each
    metric <name>__avg, __min, __max and __count (its non-null values).
    """
    step = _seconds(bucket_seconds)
    window_end = _instant(end)

    series = (
        func.generate_series(_instant(start), window_end, step)
        .table_valued("bucket_start")
        .render_derived(name="g")
    )
    # generate_series includes its stop value; the window excludes `end`.
    buckets = select(series.c.bucket_start).where(series.c.bucket_start < window_end).cte("buckets")

    bucket_of_snapshot = func.date_bin(step, Snapshot.timestamp, _instant(start))
    statistics = [func.count().label("samples")]
    for metric in metrics:
        value = metric.expression()
        statistics += [
            func.avg(value).label(stat_column(metric.name, "avg")),
            func.min(value).label(stat_column(metric.name, "min")),
            func.max(value).label(stat_column(metric.name, "max")),
            func.count(value).label(stat_column(metric.name, "count")),
        ]
    aggregated = (
        select(bucket_of_snapshot.label("bucket_start"), *statistics)
        .where(*_in_window(hostname, start, end))
        # By position: repeating date_bin(...) here would send its parameters a second time,
        # and PostgreSQL does not treat expressions with different parameters as the same.
        .group_by(literal_column("1"))
        .cte("agg")
    )

    # Only counts become 0 for an empty bucket; avg/min/max stay NULL (no value invented).
    columns = [
        buckets.c.bucket_start,
        func.least(buckets.c.bucket_start + step, window_end).label("bucket_end"),
        func.coalesce(aggregated.c.samples, 0).label("samples"),
    ]
    for metric in metrics:
        columns += [
            aggregated.c[stat_column(metric.name, "avg")],
            aggregated.c[stat_column(metric.name, "min")],
            aggregated.c[stat_column(metric.name, "max")],
            func.coalesce(aggregated.c[stat_column(metric.name, "count")], 0).label(
                stat_column(metric.name, "count")
            ),
        ]
    return (
        select(*columns)
        .select_from(
            buckets.outerjoin(aggregated, aggregated.c.bucket_start == buckets.c.bucket_start)
        )
        .order_by(buckets.c.bucket_start)
    )


def sample_bounds_query(hostname: str, start: datetime, end: datetime) -> Select:
    """First and last snapshot time in [start, end) (both NULL when there are none)."""
    return select(
        func.min(Snapshot.timestamp).label("first"),
        func.max(Snapshot.timestamp).label("last"),
    ).where(*_in_window(hostname, start, end))


def interior_gaps_query(hostname: str, start: datetime, end: datetime, limit_seconds: float) -> Select:
    """Pairs of consecutive snapshots in [start, end) more than `limit_seconds` apart, oldest
    first. Gaps at the window edges are added by windows.assemble_gaps.

    Ordered by timestamp alone: snapshots with equal timestamps are 0 s apart in any order, so
    a tie-breaker cannot change which pairs are gaps, and without one PostgreSQL can read the
    (hostname, timestamp) index in order instead of sorting every row in the window.
    """
    previous = func.lag(Snapshot.timestamp).over(order_by=Snapshot.timestamp)
    ordered = (
        select(previous.label("previous"), Snapshot.timestamp.label("current"))
        .where(*_in_window(hostname, start, end))
        .subquery("ordered")
    )
    return (
        select(ordered.c.previous, ordered.c.current)
        .where(ordered.c.current - ordered.c.previous > _seconds(limit_seconds))
        .order_by(ordered.c.current)
    )


def host_exists_query(hostname: str) -> Select:
    """Any one snapshot id for the host, to tell an unknown host from an empty window."""
    return select(Snapshot.id).where(Snapshot.hostname == hostname).limit(1)
