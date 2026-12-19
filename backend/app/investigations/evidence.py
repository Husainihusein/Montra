"""Evidence: one host's stored snapshots for a time window, as plain Python data.

build_evidence() is the only function here that knows about database rows. Everything else,
and every rule, works on Sample / Series / EvidenceBundle, so rules can be tested by building
samples directly, without a database.

Coverage is measured against the *expected* collection interval (INVESTIGATION_LIMITS), not
the observed one: if the agent was offline for most of the window, the few samples left would
make the observed interval look long and the coverage look healthy. Observed intervals are
used only to find gaps and to notice when the agent reports at a different rate.
"""

import math
import statistics
from dataclasses import dataclass, fields
from datetime import datetime, timedelta
from functools import cached_property

from app.thresholds import InvestigationLimits


@dataclass(frozen=True)
class InterfaceSample:
    """Errors and drops on one interface during one sample interval (None = no interval yet)."""

    name: str
    errors_in: int | None = None
    errors_out: int | None = None
    drops_in: int | None = None
    drops_out: int | None = None


@dataclass(frozen=True)
class Sample:
    """One stored snapshot. Field names match metric_snapshots columns (the metric names used
    in observations and evidence references). Phase 1 metrics are None for older agents."""

    snapshot_id: int
    timestamp: datetime
    logical_cores: int
    cpu_usage_percent: float
    memory_total_gb: float
    memory_available_gb: float
    memory_usage_percent: float
    disk_path: str
    disk_total_gb: float
    disk_used_gb: float
    disk_free_gb: float
    disk_usage_percent: float
    load_1: float | None = None
    load_5: float | None = None
    load_15: float | None = None
    cpu_user_percent: float | None = None
    cpu_system_percent: float | None = None
    cpu_iowait_percent: float | None = None
    cpu_steal_percent: float | None = None
    swap_total_gb: float | None = None
    swap_used_gb: float | None = None
    swap_usage_percent: float | None = None
    swap_in_mb_s: float | None = None
    swap_out_mb_s: float | None = None
    disk_device: str | None = None
    disk_read_mb_s: float | None = None
    disk_write_mb_s: float | None = None
    disk_read_iops: float | None = None
    disk_write_iops: float | None = None
    disk_inodes_total: int | None = None
    disk_inodes_used: int | None = None
    disk_inodes_usage_percent: float | None = None
    # None: the agent did not report interfaces. (): it reported none worth checking.
    interfaces: tuple[InterfaceSample, ...] | None = None


@dataclass(frozen=True)
class Point:
    snapshot_id: int
    timestamp: datetime
    value: float


@dataclass(frozen=True)
class Series:
    """One metric across the window, oldest first. Samples where it was None are skipped."""

    metric: str
    points: tuple[Point, ...]

    @property
    def available(self) -> int:
        return len(self.points)

    @property
    def values(self) -> list[float]:
        return [point.value for point in self.points]

    @property
    def mean(self) -> float | None:
        return statistics.fmean(self.values) if self.points else None

    @property
    def minimum(self) -> float | None:
        return min(self.values) if self.points else None

    @property
    def maximum(self) -> float | None:
        return max(self.values) if self.points else None

    @property
    def latest(self) -> Point | None:
        return self.points[-1] if self.points else None

    @property
    def peak(self) -> Point | None:
        """The first point with the highest value (the snapshot to cite as the worst moment)."""
        return max(self.points, key=lambda point: point.value) if self.points else None

    @property
    def p95(self) -> float | None:
        """95th percentile: the level the metric stayed under 95% of the time."""
        if not self.points:
            return None
        if len(self.points) == 1:
            return self.points[0].value
        return statistics.quantiles(self.values, n=20, method="inclusive")[18]

    def fraction_at_or_above(self, threshold: float) -> float | None:
        """Share of available values >= threshold, or None when there are no values."""
        if not self.points:
            return None
        return sum(1 for value in self.values if value >= threshold) / len(self.points)

    def slope_per_hour(self) -> float | None:
        """Least-squares growth per hour, or None if it can't be calculated."""
        if len(self.points) < 2:
            return None
        start = self.points[0].timestamp
        hours = [(point.timestamp - start).total_seconds() / 3600 for point in self.points]
        try:
            return statistics.linear_regression(hours, self.values).slope
        except statistics.StatisticsError:
            # All points at the same instant: no time axis to fit against.
            return None

    def map(self, metric: str, transform) -> "Series":
        """A derived series, e.g. load per core."""
        return Series(
            metric,
            tuple(Point(p.snapshot_id, p.timestamp, transform(p.value)) for p in self.points),
        )


@dataclass(frozen=True)
class Sufficiency:
    """Whether a series has enough values to judge, and why not if it doesn't."""

    enough: bool
    available: int
    expected: int
    coverage: float
    reason: str | None = None


@dataclass(frozen=True)
class Gap:
    """A stretch of the window with no samples (agent offline, stopped or not yet started)."""

    start: datetime
    end: datetime

    @property
    def seconds(self) -> float:
        return (self.end - self.start).total_seconds()


@dataclass(frozen=True)
class EvidenceBundle:
    hostname: str
    window_start: datetime
    window_end: datetime
    samples: tuple[Sample, ...]
    limits: InvestigationLimits

    # --- Window and coverage ---

    @property
    def window_seconds(self) -> float:
        return (self.window_end - self.window_start).total_seconds()

    @property
    def window_minutes(self) -> float:
        return self.window_seconds / 60

    @property
    def expected_interval_seconds(self) -> float:
        return self.limits.expected_interval_seconds

    @property
    def expected_samples(self) -> int:
        """How many samples a healthy agent would have sent in this window."""
        return max(1, math.floor(self.window_seconds / self.expected_interval_seconds))

    @property
    def sample_coverage(self) -> float:
        """Samples received as a share of samples expected (capped at 1)."""
        return min(1.0, len(self.samples) / self.expected_samples)

    @cached_property
    def intervals_seconds(self) -> list[float]:
        return [
            (later.timestamp - earlier.timestamp).total_seconds()
            for earlier, later in zip(self.samples, self.samples[1:])
        ]

    @property
    def observed_median_interval_seconds(self) -> float | None:
        """Typical observed interval. Informational only: never used to compute coverage."""
        return statistics.median(self.intervals_seconds) if self.intervals_seconds else None

    @cached_property
    def gaps(self) -> tuple[Gap, ...]:
        """Stretches longer than gap_factor x expected interval with no samples, including
        before the first and after the last sample in the window."""
        limit = timedelta(seconds=self.limits.gap_factor * self.expected_interval_seconds)
        if not self.samples:
            return (Gap(self.window_start, self.window_end),)
        boundaries = [self.window_start, *(s.timestamp for s in self.samples), self.window_end]
        return tuple(
            Gap(earlier, later)
            for earlier, later in zip(boundaries, boundaries[1:])
            if later - earlier > limit
        )

    @property
    def largest_gap(self) -> Gap | None:
        return max(self.gaps, key=lambda gap: gap.seconds) if self.gaps else None

    @property
    def total_gap_seconds(self) -> float:
        return sum(gap.seconds for gap in self.gaps)

    # --- Series ---

    @cached_property
    def _series_cache(self) -> dict[str, Series]:
        return {}

    def series(self, metric: str) -> Series:
        """All non-None values of one Sample field, oldest first."""
        if metric not in self._series_cache:
            self._series_cache[metric] = Series(
                metric,
                tuple(
                    Point(s.snapshot_id, s.timestamp, float(getattr(s, metric)))
                    for s in self.samples
                    if getattr(s, metric) is not None
                ),
            )
        return self._series_cache[metric]

    def sufficiency(self, available: int, label: str) -> Sufficiency:
        """Whether `available` values are enough evidence, judged against the expected count."""
        expected = self.expected_samples
        coverage = min(1.0, available / expected)
        if available == 0:
            reason = (
                f"No {label} data in this window. Either the agent was not running, or it is "
                "older than this metric or the system cannot provide it."
            )
        elif available < self.limits.min_samples:
            reason = (
                f"Only {available} {label} values in this window; at least "
                f"{self.limits.min_samples} are needed."
            )
        elif coverage < self.limits.min_coverage:
            reason = (
                f"Only {available} of about {expected} expected samples ({coverage:.0%}) have "
                f"{label} data; at least {self.limits.min_coverage:.0%} is needed to judge it."
            )
        else:
            reason = None
        return Sufficiency(reason is None, available, expected, coverage, reason)

    def series_sufficiency(self, series: Series, label: str) -> Sufficiency:
        return self.sufficiency(series.available, label)

    @property
    def latest(self) -> Sample | None:
        return self.samples[-1] if self.samples else None

    def metric_coverage(self, metric: str) -> float:
        return min(1.0, self.series(metric).available / self.expected_samples)

    @property
    def interface_samples(self) -> tuple[Sample, ...]:
        """Samples in which the agent reported per-interface counters (possibly empty)."""
        return tuple(s for s in self.samples if s.interfaces is not None)

    def summary(self) -> dict:
        """Stored with the investigation: the evidence's shape and the limits that were used."""
        largest = self.largest_gap
        coverage_metrics = (
            "cpu_usage_percent", "load_1", "cpu_iowait_percent", "cpu_steal_percent",
            "memory_usage_percent", "swap_total_gb", "swap_in_mb_s", "disk_usage_percent",
            "disk_read_iops", "disk_inodes_usage_percent",
        )
        metric_coverage = {metric: round(self.metric_coverage(metric), 3) for metric in coverage_metrics}
        metric_coverage["network_interfaces"] = round(
            min(1.0, len(self.interface_samples) / self.expected_samples), 3
        )
        return {
            "samples": len(self.samples),
            "expected_samples": self.expected_samples,
            "sample_coverage": round(self.sample_coverage, 3),
            "expected_interval_seconds": self.expected_interval_seconds,
            "observed_median_interval_seconds": self.observed_median_interval_seconds,
            "first_sample_at": self.samples[0].timestamp.isoformat() if self.samples else None,
            "last_sample_at": self.samples[-1].timestamp.isoformat() if self.samples else None,
            "gap_count": len(self.gaps),
            "largest_gap_seconds": round(largest.seconds, 1) if largest else None,
            "total_gap_seconds": round(self.total_gap_seconds, 1),
            "metric_coverage": metric_coverage,
            "limits": self.limits.model_dump(),
        }


SAMPLE_COLUMNS = tuple(
    field.name for field in fields(Sample) if field.name not in ("snapshot_id", "interfaces")
)


def sample_from_record(record) -> Sample:
    """Convert one MetricSnapshotRecord (database row) into a Sample."""
    interfaces = None
    if record.network_interfaces is not None:
        interfaces = tuple(InterfaceSample(**entry) for entry in record.network_interfaces)
    return Sample(
        snapshot_id=record.id,
        interfaces=interfaces,
        **{column: getattr(record, column) for column in SAMPLE_COLUMNS},
    )


def build_evidence(
    records, hostname: str, window_start: datetime, window_end: datetime, limits: InvestigationLimits
) -> EvidenceBundle:
    """Build the EvidenceBundle from rows returned by snapshots_in_window_query (oldest first)."""
    samples = tuple(sample_from_record(record) for record in records)
    return EvidenceBundle(hostname, window_start, window_end, samples, limits)
