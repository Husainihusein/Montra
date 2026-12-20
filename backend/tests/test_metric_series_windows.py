"""Tests for the pure series window rules: expected samples, bucket sizes and gaps.

The parity tests compare against the investigation engine's EvidenceBundle, so a chart of an
investigation window always agrees with the investigation about expected samples and gaps.
"""

from datetime import datetime, timedelta, timezone

import pytest

from app.investigations.evidence import EvidenceBundle
from app.metric_series.windows import (
    BUCKET_SECONDS,
    Gap,
    bucket_count,
    choose_bucket_seconds,
    expected_samples,
    find_gaps,
    gap_limit,
    summarize_gaps,
)
from app.thresholds import INVESTIGATION_LIMITS
from investigation_factories import make_sample

START = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
LIMIT = gap_limit(INVESTIGATION_LIMITS)
US = timedelta(microseconds=1)


def at(seconds: float) -> datetime:
    return START + timedelta(seconds=seconds)


def evidence_gaps(timestamps: list[datetime], end: datetime) -> list[tuple[datetime, datetime]]:
    """EvidenceBundle.gaps for samples at these timestamps."""
    samples = tuple(make_sample(0, snapshot_id=i + 1, timestamp=t) for i, t in enumerate(timestamps))
    bundle = EvidenceBundle("montra-dev", START, end, samples, INVESTIGATION_LIMITS)
    return [(gap.start, gap.end) for gap in bundle.gaps]


def series_gaps(timestamps: list[datetime], end: datetime) -> list[tuple[datetime, datetime]]:
    return [(gap.start, gap.end) for gap in find_gaps(timestamps, START, end, LIMIT)]


# --- expected_samples -------------------------------------------------------------


@pytest.mark.parametrize(
    ("window", "expected"),
    [
        (timedelta(minutes=15), 150),
        (timedelta(minutes=15, seconds=5), 150),  # rounded down
        (timedelta(seconds=11), 1),
        (timedelta(seconds=10), 1),
        (US, 1),  # never below 1
        (timedelta(hours=24), 14400),
        (timedelta(days=7), 100800),
    ],
)
def test_expected_samples_rounds_down_and_is_at_least_one(window: timedelta, expected: int) -> None:
    assert expected_samples(START, START + window, INVESTIGATION_LIMITS) == expected


@pytest.mark.parametrize(
    "window",
    [timedelta(minutes=15), timedelta(minutes=15, seconds=5), timedelta(seconds=10), US,
     timedelta(seconds=17.999999), timedelta(hours=24), timedelta(days=7, microseconds=-1)],
)
def test_expected_samples_matches_evidence_bundle(window: timedelta) -> None:
    bundle = EvidenceBundle("montra-dev", START, START + window, (), INVESTIGATION_LIMITS)

    assert expected_samples(START, START + window, INVESTIGATION_LIMITS) == bundle.expected_samples


# --- Bucket sizes -------------------------------------------------------------------


def test_bucket_sequence_is_sorted_and_contains_three_minutes() -> None:
    assert list(BUCKET_SECONDS) == sorted(set(BUCKET_SECONDS))
    assert 180 in BUCKET_SECONDS
    assert BUCKET_SECONDS[0] == 10 and BUCKET_SECONDS[-1] == 86400


@pytest.mark.parametrize(
    ("window", "max_points", "bucket", "count"),
    [
        (timedelta(minutes=50), 500, 10, 300),
        (timedelta(hours=1), 500, 10, 360),
        (timedelta(hours=6), 500, 60, 360),
        (timedelta(hours=24), 500, 180, 480),  # 86400 / 500 = 172.8 -> 180
        (timedelta(days=7), 500, 1800, 336),
        (timedelta(days=7), 10, 86400, 7),  # the worst case still fits
        (timedelta(hours=24), 2000, 60, 1440),
    ],
)
def test_smallest_bucket_that_fits_is_chosen(window: timedelta, max_points: int, bucket: int, count: int) -> None:
    end = START + window

    assert choose_bucket_seconds(START, end, max_points) == bucket
    assert bucket_count(START, end, bucket) == count


def test_exact_fit_uses_the_smaller_bucket_and_one_microsecond_more_does_not() -> None:
    # 500 buckets of 10 s exactly fill 5000 s; one microsecond more needs a 501st bucket.
    assert choose_bucket_seconds(START, at(5000), 500) == 10
    assert choose_bucket_seconds(START, at(5000) + US, 500) == 15


def test_last_partial_bucket_is_counted() -> None:
    assert bucket_count(START, at(25), 10) == 3
    assert bucket_count(START, at(30), 10) == 3
    assert bucket_count(START, START + US, 10) == 1


def test_no_bucket_fits_raises() -> None:
    with pytest.raises(ValueError):
        choose_bucket_seconds(START, START + timedelta(days=30), 10)


# --- Gaps: parity with EvidenceBundle ---------------------------------------------


GAP_CASES = {
    "empty short window": ([], at(10)),
    "empty long window": ([], at(900)),
    "regular samples": ([at(i * 6) for i in range(150)], at(900)),
    "exactly at the limit is not a gap": ([at(0), at(18), at(36)], at(54)),
    "limit plus one microsecond is a gap": ([at(0), at(18) + US], at(30)),
    "edges only": ([at(100), at(106)], at(300)),
    "duplicate timestamps": ([at(0), at(0), at(6), at(6), at(60)], at(66)),
    "single sample mid-window": ([at(450)], at(900)),
    "sample exactly at the start": ([START], at(10)),
    "short window with samples": ([at(1), at(2)], at(5)),
    "microsecond timestamps": ([at(0.000001), at(19.123456), at(40)], at(41)),
}


@pytest.mark.parametrize("case", GAP_CASES.keys())
def test_gaps_match_evidence_bundle(case: str) -> None:
    timestamps, end = GAP_CASES[case]

    assert series_gaps(timestamps, end) == evidence_gaps(timestamps, end)


def test_empty_window_is_one_gap_even_when_shorter_than_the_limit() -> None:
    assert series_gaps([], at(10)) == [(START, at(10))]
    assert at(10) - START < LIMIT


def test_gaps_before_first_and_after_last_sample_are_included() -> None:
    assert series_gaps([at(100), at(106)], at(300)) == [(START, at(100)), (at(106), at(300))]


def test_gap_limit_is_three_expected_intervals() -> None:
    assert LIMIT == timedelta(seconds=18)


# --- Gap summary and truncation -------------------------------------------------


def gap(start_s: float, seconds: float) -> Gap:
    return Gap(at(start_s), at(start_s + seconds))


def test_few_gaps_are_all_listed_in_order() -> None:
    gaps = [gap(100, 20), gap(0, 30)]
    summary = summarize_gaps(gaps)

    assert summary.listed == [gap(0, 30), gap(100, 20)]
    assert summary.count == 2
    assert summary.total == timedelta(seconds=50)
    assert not summary.truncated


def test_truncation_keeps_the_largest_then_returns_them_chronologically() -> None:
    gaps = [gap(0, 20), gap(100, 50), gap(200, 30), gap(300, 40)]
    summary = summarize_gaps(gaps, max_listed=2)

    assert summary.listed == [gap(100, 50), gap(300, 40)]
    # Count and total always cover every gap.
    assert summary.count == 4
    assert summary.total == timedelta(seconds=140)
    assert summary.truncated


def test_truncation_breaks_ties_by_earlier_start() -> None:
    gaps = [gap(300, 30), gap(0, 30), gap(100, 30), gap(200, 10)]
    summary = summarize_gaps(gaps, max_listed=2)

    assert summary.listed == [gap(0, 30), gap(100, 30)]


def test_exactly_max_listed_is_not_truncated() -> None:
    gaps = [gap(i * 100, 20) for i in range(500)]
    summary = summarize_gaps(gaps)

    assert len(summary.listed) == 500
    assert not summary.truncated


def test_total_gap_time_is_exact() -> None:
    # Summing timedeltas avoids float drift (0.1 + 0.2 != 0.3).
    gaps = [Gap(at(0), at(0) + timedelta(seconds=18, microseconds=100_000)),
            Gap(at(100), at(100) + timedelta(seconds=18, microseconds=200_000))]

    assert summarize_gaps(gaps).total.total_seconds() == 36.3
