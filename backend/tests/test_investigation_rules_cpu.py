"""CPU rules and the evidence coverage rule, on synthetic evidence (no database)."""

import pytest

from app.investigations.rules import coverage, cpu
from investigation_factories import make_evidence, make_sample, make_samples


def check(result, check_id):
    return next(c for c in result.reasoning if c.id == check_id)


def observation(result, key):
    return next(o for o in result.observations if o.key == key)


# --- evidence.coverage -------------------------------------------------------------


def test_coverage_complete() -> None:
    result = coverage.evaluate(make_evidence(make_samples(150)))

    assert result.status == "ok"
    assert observation(result, "samples.coverage").value == 1.0


def test_coverage_no_samples_is_a_warning_with_the_whole_window_as_a_gap() -> None:
    result = coverage.evaluate(make_evidence([]))

    assert result.status == "warning"
    assert result.title == "No samples in this window"
    assert [ref.value for ref in result.evidence_refs if ref.note == "no samples"] == [900.0]


def test_coverage_sparse_samples_are_flagged_even_though_intervals_look_regular() -> None:
    # One sample a minute: a regular 60 s rhythm, but only 10% of expected samples.
    result = coverage.evaluate(make_evidence([make_sample(i) for i in range(0, 150, 10)]))

    assert result.status == "warning"
    assert result.title == "Sparse evidence"
    assert check(result, "samples.coverage").passed is False
    assert "about every 60.0 s" in result.summary


def test_coverage_prolonged_outage() -> None:
    result = coverage.evaluate(make_evidence(make_samples(20)))

    assert result.status == "warning"
    assert observation(result, "gaps.largest").value == pytest.approx(900 - 19 * 6)


def test_coverage_gap_with_enough_samples_is_info() -> None:
    samples = make_samples(70) + make_samples(70, start=80)

    result = coverage.evaluate(make_evidence(samples))

    assert result.status == "info"
    assert result.title == "Evidence has gaps"


def test_coverage_names_missing_phase_1_metrics() -> None:
    result = coverage.evaluate(make_evidence([make_sample(i, old_agent=True) for i in range(150)]))

    assert result.status == "info"
    assert "load average" in result.summary
    assert "per-interface network counters" in result.summary


# --- Shared: insufficient evidence is unknown, never healthy -------------------------


@pytest.mark.parametrize("rule", [cpu.load, cpu.iowait, cpu.time_split, cpu.steal])
def test_old_agent_rows_make_phase_1_cpu_rules_unknown(rule) -> None:
    result = rule(make_evidence([make_sample(i, old_agent=True) for i in range(150)]))

    assert result.status == "unknown"
    assert result.reasoning[0].passed is False
    assert "No " in result.summary


@pytest.mark.parametrize("rule", [cpu.utilisation, cpu.load, cpu.iowait, cpu.time_split, cpu.steal])
def test_no_samples_make_every_cpu_rule_unknown(rule) -> None:
    assert rule(make_evidence([])).status == "unknown"


@pytest.mark.parametrize("rule", [cpu.utilisation, cpu.load, cpu.iowait, cpu.time_split, cpu.steal])
def test_sparse_samples_make_every_cpu_rule_unknown(rule) -> None:
    # 60 samples (40% of expected) even though each one is complete.
    result = rule(make_evidence(make_samples(60)))

    assert result.status == "unknown"
    assert "at least 50% is needed" in result.summary


# --- cpu.utilisation ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("high_samples", "high", "rest", "expected"),
    [
        (150, 95.0, 10.0, "critical"),
        (120, 95.0, 10.0, "critical"),  # exactly 80% of samples >= 90%
        (119, 95.0, 76.0, "warning"),   # 79% >= 90%, but every sample >= 75%
        (119, 95.0, 10.0, "info"),      # 79% >= 90% and nothing sustained: spikes
        (150, 80.0, 10.0, "warning"),
        (30, 95.0, 10.0, "info"),
        (0, 0.0, 10.0, "ok"),
    ],
)
def test_utilisation_levels(high_samples, high, rest, expected) -> None:
    samples = make_samples(150, cpu_usage_percent=lambda i: high if i < high_samples else rest)

    assert cpu.utilisation(make_evidence(samples)).status == expected


def test_utilisation_cites_the_peak_snapshot() -> None:
    samples = make_samples(150, cpu_usage_percent=lambda i: 99.0 if i == 42 else 10.0)

    result = cpu.utilisation(make_evidence(samples))

    snapshot = next(ref for ref in result.evidence_refs if ref.kind == "snapshot")
    assert (snapshot.snapshot_id, snapshot.value) == (43, 99.0)
    assert result.status == "info"


# --- cpu.load ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("load_1", "expected"),
    [(20.0, "critical"), (16.0, "critical"), (8.0, "warning"), (7.9, "ok")],
)
def test_load_relative_to_logical_cpus(load_1, expected) -> None:
    result = cpu.load(make_evidence(make_samples(150, load_1=load_1)))  # 8 logical CPUs

    assert result.status == expected
    assert observation(result, "logical_cores.latest").value == 8


def test_high_load_with_low_cpu_points_to_waiting_tasks() -> None:
    result = cpu.load(make_evidence(make_samples(150, load_1=12.0, cpu_usage_percent=20.0)))

    assert result.status == "warning"
    assert "waiting rather than computing" in result.summary


def test_high_load_with_high_cpu_is_cpu_queueing() -> None:
    result = cpu.load(make_evidence(make_samples(150, load_1=12.0, cpu_usage_percent=95.0)))

    assert "queueing for CPU time" in result.summary


def test_load_trend_without_15_minute_value() -> None:
    result = cpu.load(make_evidence(make_samples(150, load_15=None)))

    assert result.status == "ok"
    assert observation(result, "load.trend").value is None


def test_load_with_unknown_core_count_is_unknown() -> None:
    assert cpu.load(make_evidence(make_samples(150, logical_cores=0))).status == "unknown"


# --- cpu.iowait --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("pattern", "expected"),
    [
        (lambda i: 30.0, "critical"),
        (lambda i: 25.0, "critical"),
        (lambda i: 12.0, "warning"),
        (lambda i: 40.0 if i % 10 == 0 else 1.0, "info"),  # bursts: p95 high, mean low
        (lambda i: 1.0, "ok"),
    ],
)
def test_iowait_levels(pattern, expected) -> None:
    assert cpu.iowait(make_evidence(make_samples(150, cpu_iowait_percent=pattern))).status == expected


# --- cpu.time_split ----------------------------------------------------------------


def test_time_split_not_busy_is_ok() -> None:
    assert cpu.time_split(make_evidence(make_samples(150))).status == "ok"


def test_time_split_busy_user_dominated() -> None:
    samples = make_samples(150, cpu_usage_percent=90.0, cpu_user_percent=80.0, cpu_system_percent=8.0)

    result = cpu.time_split(make_evidence(samples))

    assert (result.status, result.title) == ("info", "CPU time mostly in applications")


def test_time_split_busy_kernel_dominated() -> None:
    samples = make_samples(150, cpu_usage_percent=90.0, cpu_user_percent=30.0, cpu_system_percent=55.0)

    result = cpu.time_split(make_evidence(samples))

    assert result.title == "CPU time mostly in the kernel"
    assert observation(result, "cpu_time.system_share").value == pytest.approx(0.647, abs=1e-3)


def test_time_split_needs_system_time_too() -> None:
    assert cpu.time_split(make_evidence(make_samples(150, cpu_system_percent=None))).status == "unknown"


# --- cpu.steal ---------------------------------------------------------------------


@pytest.mark.parametrize(("steal", "expected"), [(12.0, "critical"), (5.0, "warning"), (4.9, "ok")])
def test_steal_levels(steal, expected) -> None:
    assert cpu.steal(make_evidence(make_samples(150, cpu_steal_percent=steal))).status == expected


def test_zero_steal_mentions_it_may_be_unmeasured() -> None:
    assert "not measured" in cpu.steal(make_evidence(make_samples(150))).summary


def test_load_ok_summary_counts_runnable_and_blocked_tasks() -> None:
    result = cpu.load(make_evidence(make_samples(150)))

    assert result.status == "ok"
    assert "below one runnable or blocked task per logical CPU" in result.summary
