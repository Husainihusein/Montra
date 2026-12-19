"""Tests for the EvidenceBundle: coverage, gaps, series statistics and sufficiency."""

from datetime import timedelta, timezone
from types import SimpleNamespace

import pytest

from app.investigations.evidence import Series, build_evidence, sample_from_record
from investigation_factories import WINDOW_START, make_evidence, make_sample, make_samples


# --- Coverage is measured against the expected interval -------------------------


def test_full_window_has_expected_samples_and_full_coverage() -> None:
    evidence = make_evidence(make_samples(150))

    assert evidence.expected_samples == 150  # 15 min / 6 s
    assert evidence.sample_coverage == 1.0
    assert evidence.gaps == ()
    assert evidence.observed_median_interval_seconds == 6.0


def test_sparse_samples_do_not_inflate_coverage() -> None:
    # The agent sent one sample a minute (every 10th). The observed interval is 60 s, but
    # coverage is judged against the expected 6 s: 15 of 150 samples.
    evidence = make_evidence([make_sample(i) for i in range(0, 150, 10)])

    assert evidence.observed_median_interval_seconds == 60.0
    assert evidence.expected_samples == 150
    assert evidence.sample_coverage == pytest.approx(0.1)
    # 14 gaps between samples, plus the last minute after the final sample.
    assert len(evidence.gaps) == 15


def test_prolonged_outage_shows_as_low_coverage_and_one_large_gap() -> None:
    # Agent ran for the first 2 minutes, then stopped for the remaining 13.
    evidence = make_evidence(make_samples(20))

    assert evidence.sample_coverage == pytest.approx(20 / 150)
    largest = evidence.largest_gap
    assert largest.start == WINDOW_START + timedelta(seconds=19 * 6)
    assert largest.end == WINDOW_START + timedelta(minutes=15)
    assert largest.seconds == pytest.approx(15 * 60 - 19 * 6)


def test_outage_in_the_middle_is_found() -> None:
    samples = make_samples(50) + make_samples(50, start=100)  # nothing for 5 minutes

    evidence = make_evidence(samples)

    assert len(evidence.gaps) == 1
    assert evidence.gaps[0].seconds == pytest.approx(51 * 6)


def test_agent_starting_late_leaves_a_leading_gap() -> None:
    evidence = make_evidence(make_samples(50, start=100))

    assert evidence.gaps[0].start == WINDOW_START


def test_no_samples_is_one_gap_over_the_whole_window() -> None:
    evidence = make_evidence([])

    assert evidence.sample_coverage == 0
    assert evidence.observed_median_interval_seconds is None
    assert [gap.seconds for gap in evidence.gaps] == [900]


def test_slower_collection_is_not_a_gap() -> None:
    # A busy machine reporting every 7 s stays under the 3 x 6 s gap limit.
    samples = make_samples(128, timestamp=lambda i: WINDOW_START + timedelta(seconds=7 * i))

    evidence = make_evidence(samples)

    assert evidence.gaps == ()
    assert evidence.observed_median_interval_seconds == 7.0
    assert evidence.sample_coverage == pytest.approx(128 / 150)


def test_expected_interval_comes_from_the_limits() -> None:
    from app.thresholds import INVESTIGATION_LIMITS

    limits = INVESTIGATION_LIMITS.model_copy(update={"expected_interval_seconds": 10.0})

    evidence = make_evidence(make_samples(90), limits=limits)

    assert evidence.expected_samples == 90
    assert evidence.summary()["expected_interval_seconds"] == 10.0


# --- Per-metric coverage and sufficiency ----------------------------------------


def test_mixed_old_and_new_agent_rows_have_per_metric_coverage() -> None:
    samples = [make_sample(i, old_agent=i < 140) for i in range(150)]  # last 10 from a new agent

    evidence = make_evidence(samples)

    assert evidence.metric_coverage("cpu_usage_percent") == 1.0
    assert evidence.metric_coverage("load_1") == pytest.approx(10 / 150)
    assert len(evidence.interface_samples) == 10


@pytest.mark.parametrize(
    ("available", "enough", "reason_part"),
    [
        (0, False, "No load data"),
        (9, False, "at least 10 are needed"),
        (74, False, "at least 50% is needed"),
        (75, True, None),
        (150, True, None),
    ],
)
def test_sufficiency_needs_minimum_count_and_coverage(available, enough, reason_part) -> None:
    sufficiency = make_evidence([]).sufficiency(available, "load")

    assert sufficiency.enough is enough
    assert sufficiency.expected == 150
    if reason_part:
        assert reason_part in sufficiency.reason
    else:
        assert sufficiency.reason is None


# --- Series statistics -----------------------------------------------------------


def test_series_statistics() -> None:
    evidence = make_evidence(make_samples(100, cpu_usage_percent=lambda i: float(i + 1)))
    series = evidence.series("cpu_usage_percent")

    assert series.available == 100
    assert series.mean == 50.5
    assert series.minimum == 1.0
    assert series.maximum == 100.0
    assert series.latest.value == 100.0
    assert series.peak.snapshot_id == 100
    assert series.p95 == pytest.approx(95.05)
    assert series.fraction_at_or_above(91) == 0.1


def test_series_skips_missing_values() -> None:
    samples = make_samples(10, load_1=lambda i: None if i % 2 else 1.0)

    assert make_evidence(samples).series("load_1").available == 5


def test_empty_series_returns_none_not_zero() -> None:
    series = Series("load_1", ())

    assert (series.mean, series.p95, series.maximum, series.latest, series.peak) == (None,) * 5
    assert series.fraction_at_or_above(1) is None
    assert series.slope_per_hour() is None


def test_slope_per_hour() -> None:
    # +0.01 GB every 6 s = +6 GB per hour.
    samples = make_samples(100, disk_used_gb=lambda i: 40 + 0.01 * i)

    slope = make_evidence(samples).series("disk_used_gb").slope_per_hour()

    assert slope == pytest.approx(6.0)


def test_single_value_series() -> None:
    series = make_evidence(make_samples(1)).series("cpu_usage_percent")

    assert series.p95 == 10.0
    assert series.slope_per_hour() is None


# --- From database rows ----------------------------------------------------------


def record(**overrides) -> SimpleNamespace:
    sample = make_sample(0)
    values = {name: getattr(sample, name) for name in sample.__dataclass_fields__}
    values.pop("snapshot_id")
    values.pop("interfaces")
    values.update(id=42, network_interfaces=[{"name": "eth0", "errors_in": 0, "errors_out": 0, "drops_in": 2, "drops_out": None}])
    values.update(overrides)
    return SimpleNamespace(**values)


def test_sample_from_record_maps_columns_and_interfaces() -> None:
    sample = sample_from_record(record())

    assert sample.snapshot_id == 42
    assert sample.cpu_usage_percent == 10.0
    assert sample.interfaces[0].name == "eth0"
    assert sample.interfaces[0].drops_in == 2
    assert sample.interfaces[0].drops_out is None


def test_sample_from_record_keeps_null_interfaces_distinct_from_empty() -> None:
    assert sample_from_record(record(network_interfaces=None)).interfaces is None
    assert sample_from_record(record(network_interfaces=[])).interfaces == ()


def test_build_evidence_and_summary() -> None:
    end = WINDOW_START + timedelta(minutes=15)

    evidence = build_evidence([record()], "montra-dev", WINDOW_START, end, make_evidence([]).limits)
    summary = evidence.summary()

    assert evidence.hostname == "montra-dev"
    assert summary["samples"] == 1
    assert summary["expected_samples"] == 150
    assert summary["metric_coverage"]["network_interfaces"] == pytest.approx(1 / 150, abs=1e-3)
    assert summary["limits"]["expected_interval_seconds"] == 6.0
    assert summary["first_sample_at"] == WINDOW_START.astimezone(timezone.utc).isoformat()
