"""Load a metric series: choose raw or bucketed, run the queries, shape the response.

Read-only: this module only runs SELECT statements.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app.metric_series.catalog import SeriesMetric
from app.metric_series.queries import (
    bucketed_series_query,
    host_exists_query,
    interior_gaps_query,
    raw_series_query,
    sample_bounds_query,
    stat_column,
)
from app.metric_series.schemas import (
    BucketedMetricSeries,
    BucketSeriesPoint,
    BucketStats,
    RawMetricSeries,
    RawSeriesPoint,
    SeriesGap,
    SeriesMetricInfo,
)
from app.metric_series.windows import (
    Gap,
    assemble_gaps,
    choose_bucket_seconds,
    expected_samples,
    find_gaps,
    gap_limit,
    summarize_gaps,
)
from app.thresholds import INVESTIGATION_LIMITS, InvestigationLimits


class HostNotFoundError(Exception):
    """The host has never reported a snapshot (most likely a typo)."""


@dataclass(frozen=True)
class SeriesRequest:
    hostname: str
    metrics: tuple[SeriesMetric, ...]
    start: datetime
    end: datetime
    max_points: int


def _utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc)


def _number(value: float | int | Decimal | None) -> float | None:
    """A database number as float (avg of an integer column arrives as Decimal); None stays None."""
    return None if value is None else float(value)


def _ensure_host_exists(db: Session, hostname: str) -> None:
    if db.scalar(host_exists_query(hostname)) is None:
        raise HostNotFoundError(hostname)


def _common_fields(request: SeriesRequest, limits: InvestigationLimits, samples: int,
                   available: dict[str, int], gaps: Sequence[Gap]) -> dict:
    summary = summarize_gaps(gaps)
    return dict(
        hostname=request.hostname,
        start=_utc(request.start),
        end=_utc(request.end),
        expected_interval_seconds=limits.expected_interval_seconds,
        expected_samples=expected_samples(request.start, request.end, limits),
        samples=samples,
        metrics=[
            SeriesMetricInfo(name=m.name, unit=m.unit, derived=m.derived, available=available[m.name])
            for m in request.metrics
        ],
        gaps=[SeriesGap(start=_utc(g.start), end=_utc(g.end), seconds=g.seconds) for g in summary.listed],
        gap_count=summary.count,
        total_gap_seconds=summary.total.total_seconds(),
        gaps_truncated=summary.truncated,
    )


def _raw(db: Session, request: SeriesRequest, limits: InvestigationLimits, rows) -> RawMetricSeries:
    if not rows:
        _ensure_host_exists(db, request.hostname)
    points = [
        RawSeriesPoint(
            timestamp=_utc(row.timestamp),
            snapshot_id=row.snapshot_id,
            values={m.name: _number(row._mapping[m.name]) for m in request.metrics},
        )
        for row in rows
    ]
    available = {
        m.name: sum(1 for point in points if point.values[m.name] is not None) for m in request.metrics
    }
    gaps = find_gaps([row.timestamp for row in rows], request.start, request.end, gap_limit(limits))
    return RawMetricSeries(
        **_common_fields(request, limits, len(rows), available, gaps), points=points
    )


def _bucketed(db: Session, request: SeriesRequest, limits: InvestigationLimits) -> BucketedMetricSeries:
    bucket_seconds = choose_bucket_seconds(request.start, request.end, request.max_points)
    rows = db.execute(
        bucketed_series_query(request.hostname, request.start, request.end, request.metrics, bucket_seconds)
    ).all()

    points = []
    for row in rows:
        values = {}
        for m in request.metrics:
            values[m.name] = BucketStats(
                avg=_number(row._mapping[stat_column(m.name, "avg")]),
                min=_number(row._mapping[stat_column(m.name, "min")]),
                max=_number(row._mapping[stat_column(m.name, "max")]),
                count=row._mapping[stat_column(m.name, "count")],
            )
        points.append(
            BucketSeriesPoint(
                start=_utc(row.bucket_start), end=_utc(row.bucket_end), samples=row.samples, values=values
            )
        )

    # The buckets split [start, end) without overlap, so their sum is every snapshot in it.
    samples = sum(point.samples for point in points)
    available = {m.name: sum(point.values[m.name].count for point in points) for m in request.metrics}

    limit = gap_limit(limits)
    if samples == 0:
        _ensure_host_exists(db, request.hostname)
        gaps = assemble_gaps((), None, None, request.start, request.end, limit)
    else:
        bounds = db.execute(sample_bounds_query(request.hostname, request.start, request.end)).one()
        interior = db.execute(
            interior_gaps_query(request.hostname, request.start, request.end, limit.total_seconds())
        ).all()
        gaps = assemble_gaps(
            [(pair.previous, pair.current) for pair in interior],
            bounds.first, bounds.last, request.start, request.end, limit,
        )

    return BucketedMetricSeries(
        **_common_fields(request, limits, samples, available, gaps),
        bucket_seconds=bucket_seconds,
        points=points,
    )


def load_series(
    db: Session, request: SeriesRequest, limits: InvestigationLimits = INVESTIGATION_LIMITS
) -> RawMetricSeries | BucketedMetricSeries:
    """The series for one host and window.

    Raw (the actual snapshots) when they fit in max_points; otherwise bucketed. When the
    expected count already exceeds max_points the raw query is skipped. When it fits but the
    agent reported faster than expected, the raw query reads max_points + 1 rows, sees the
    overflow and falls back to buckets.
    """
    if expected_samples(request.start, request.end, limits) <= request.max_points:
        rows = db.execute(
            raw_series_query(request.hostname, request.start, request.end, request.metrics,
                             limit=request.max_points + 1)
        ).all()
        if len(rows) <= request.max_points:
            return _raw(db, request, limits, rows)
    return _bucketed(db, request, limits)
