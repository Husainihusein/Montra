"""Pure rules for a series window: expected samples, bucket sizes and reporting gaps.

Nothing here touches the database, so every rule is tested with plain datetimes.

expected_samples() and the gap rules deliberately match the investigation engine's
EvidenceBundle (app/investigations/evidence.py), so a chart of an investigation's window
reports the same expected count and the same gaps as the investigation itself. The limits
(expected interval, gap factor) come from the same INVESTIGATION_LIMITS.
"""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.thresholds import InvestigationLimits

ONE_MICROSECOND = timedelta(microseconds=1)

# Bucket lengths in seconds, smallest first. The smallest one that keeps the number of
# buckets within max_points is used.
BUCKET_SECONDS: tuple[int, ...] = (
    10, 15, 20, 30,                                         # seconds
    60, 120, 180, 300, 600, 900, 1200, 1800,                # 1, 2, 3, 5, 10, 15, 20, 30 min
    3600, 7200, 10800, 14400, 21600, 28800, 43200, 86400,   # 1, 2, 3, 4, 6, 8, 12, 24 h
)

# How many gaps a response lists; gap_count and total_gap_seconds always cover all of them.
MAX_LISTED_GAPS = 500


def expected_samples(start: datetime, end: datetime, limits: InvestigationLimits) -> int:
    """How many samples a healthy agent would send in [start, end): rounded down, at least 1.

    The same formula as EvidenceBundle.expected_samples.
    """
    window_seconds = (end - start).total_seconds()
    return max(1, math.floor(window_seconds / limits.expected_interval_seconds))


def bucket_count(start: datetime, end: datetime, bucket_seconds: int) -> int:
    """Number of buckets of `bucket_seconds` covering [start, end), the last one possibly partial.

    Uses whole microseconds, so float rounding can never add or lose a bucket.
    """
    span_us = (end - start) // ONE_MICROSECOND
    bucket_us = bucket_seconds * 1_000_000
    return -(-span_us // bucket_us)  # ceiling division


def choose_bucket_seconds(start: datetime, end: datetime, max_points: int) -> int:
    """The smallest bucket length in BUCKET_SECONDS giving at most `max_points` buckets."""
    for seconds in BUCKET_SECONDS:
        if bucket_count(start, end, seconds) <= max_points:
            return seconds
    raise ValueError("window too long for max_points; no bucket size fits")


@dataclass(frozen=True)
class Gap:
    """A stretch of the window with no samples."""

    start: datetime
    end: datetime

    @property
    def duration(self) -> timedelta:
        return self.end - self.start

    @property
    def seconds(self) -> float:
        return self.duration.total_seconds()


def gap_limit(limits: InvestigationLimits) -> timedelta:
    """A pause longer than this (strictly) is a gap: gap_factor x the expected interval."""
    return timedelta(seconds=limits.gap_factor * limits.expected_interval_seconds)


def assemble_gaps(
    interior: Iterable[tuple[datetime, datetime]],
    first: datetime | None,
    last: datetime | None,
    start: datetime,
    end: datetime,
    limit: timedelta,
) -> list[Gap]:
    """All gaps in [start, end), given the interior gaps and the first/last sample times.

    `interior` must hold exactly the pairs of consecutive samples further apart than `limit`,
    oldest first. Matches EvidenceBundle.gaps:
    - no samples: one gap covering the whole window, however short the window is;
    - otherwise the boundaries are [start, first, ..., last, end], and any neighbours more
      than `limit` apart form a gap (so a gap before the first or after the last sample
      counts too). Exactly `limit` apart is not a gap.
    """
    if first is None or last is None:
        return [Gap(start, end)]
    gaps = []
    if first - start > limit:
        gaps.append(Gap(start, first))
    gaps.extend(Gap(earlier, later) for earlier, later in interior)
    if end - last > limit:
        gaps.append(Gap(last, end))
    return gaps


def find_gaps(timestamps: Sequence[datetime], start: datetime, end: datetime, limit: timedelta) -> list[Gap]:
    """Gaps in [start, end) from sample timestamps sorted oldest first (see assemble_gaps)."""
    if not timestamps:
        return assemble_gaps((), None, None, start, end, limit)
    interior = [
        (earlier, later)
        for earlier, later in zip(timestamps, timestamps[1:])
        if later - earlier > limit
    ]
    return assemble_gaps(interior, timestamps[0], timestamps[-1], start, end, limit)


@dataclass(frozen=True)
class GapSummary:
    listed: list[Gap]
    count: int
    total: timedelta

    @property
    def truncated(self) -> bool:
        return len(self.listed) < self.count


def summarize_gaps(gaps: Sequence[Gap], max_listed: int = MAX_LISTED_GAPS) -> GapSummary:
    """Count and total every gap; list at most `max_listed` of them.

    When there are too many, the largest are kept (ties broken by the earlier start, so the
    choice is deterministic) and then returned in chronological order.
    """
    total = sum((gap.duration for gap in gaps), timedelta())
    if len(gaps) <= max_listed:
        listed = sorted(gaps, key=lambda gap: gap.start)
    else:
        largest = sorted(gaps, key=lambda gap: (-gap.duration, gap.start))[:max_listed]
        listed = sorted(largest, key=lambda gap: gap.start)
    return GapSummary(listed=listed, count=len(gaps), total=total)
