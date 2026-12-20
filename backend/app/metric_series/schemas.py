"""Pydantic models for GET /api/v1/metrics/series.

A response is either "raw" (the actual snapshots, each with its exact timestamp and id) or
"bucketed" (fixed-length buckets with avg/min/max per metric), told apart by `resolution`.

Three kinds of missing data are kept apart, and none is ever filled in:
- the agent sent nothing: a gap in `gaps` (and, when bucketed, a bucket with samples = 0);
- a snapshot arrived without this metric: its value is null, and `available` counts the rest;
- the host never reported at all: 404, not an empty series.

Timestamps are UTC with microseconds. JavaScript dates keep only milliseconds, so raw points
carry snapshot_id for exact matching (e.g. with a finding's peak snapshot).
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field


class SeriesMetricInfo(BaseModel):
    name: str
    unit: str | None
    # True for a per-snapshot sum of other columns (e.g. disk_iops = read + write IOPS).
    derived: bool
    # Non-null values of this metric in the window (the metric's availability, separate from
    # how many snapshots arrived).
    available: int


class SeriesGap(BaseModel):
    """A stretch of the window with no snapshots (same rules as an investigation's gaps)."""

    start: datetime
    end: datetime
    seconds: float


class RawSeriesPoint(BaseModel):
    timestamp: datetime
    snapshot_id: int
    # Metric name -> value; null when the snapshot did not have it.
    values: dict[str, float | None]


class BucketStats(BaseModel):
    """One metric within one bucket. avg/min/max are null when count is 0."""

    avg: float | None
    min: float | None
    max: float | None
    # Snapshots in the bucket that had a value for this metric.
    count: int


class BucketSeriesPoint(BaseModel):
    start: datetime
    # The bucket's end; the last bucket ends at the window end, so it may be shorter.
    end: datetime
    # All snapshots in the bucket, with or without values for the requested metrics.
    samples: int
    values: dict[str, BucketStats]


class MetricSeriesBase(BaseModel):
    hostname: str
    start: datetime
    end: datetime
    expected_interval_seconds: float
    # max(1, floor(window seconds / expected interval)), as for investigations.
    expected_samples: int
    # Snapshots actually stored in [start, end), in both resolutions.
    samples: int
    metrics: list[SeriesMetricInfo]
    # At most 500: the largest, in chronological order. gap_count and total_gap_seconds
    # always cover every gap.
    gaps: list[SeriesGap]
    gap_count: int
    total_gap_seconds: float
    gaps_truncated: bool


class RawMetricSeries(MetricSeriesBase):
    resolution: Literal["raw"] = "raw"
    bucket_seconds: None = None
    points: list[RawSeriesPoint]


class BucketedMetricSeries(MetricSeriesBase):
    resolution: Literal["bucketed"] = "bucketed"
    bucket_seconds: int
    points: list[BucketSeriesPoint]


MetricSeriesResponse = Annotated[RawMetricSeries | BucketedMetricSeries, Field(discriminator="resolution")]
