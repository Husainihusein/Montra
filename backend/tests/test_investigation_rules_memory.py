"""Memory rules on synthetic evidence (no database)."""

import pytest

from app.investigations.rules import memory
from investigation_factories import make_evidence, make_sample, make_samples


def check(result, check_id):
    return next(c for c in result.reasoning if c.id == check_id)


# --- memory.pressure ---------------------------------------------------------------


def test_normal_memory_explains_cache_is_not_counted() -> None:
    result = memory.pressure(make_evidence(make_samples(150)))

    assert result.status == "ok"
    assert "page cache" in result.summary


def test_critical_usage_with_active_swapping_is_critical() -> None:
    samples = make_samples(150, memory_usage_percent=95.0, memory_available_gb=0.8, swap_in_mb_s=2.0)

    result = memory.pressure(make_evidence(samples))

    assert result.status == "critical"
    assert check(result, "swap_in.active_fraction").passed is True


def test_critical_usage_without_swapping_is_a_warning_not_thrashing() -> None:
    result = memory.pressure(make_evidence(make_samples(150, memory_usage_percent=95.0)))

    assert (result.status, result.title) == ("warning", "Memory nearly exhausted")
    assert "not thrashing yet" in result.summary


def test_warning_usage() -> None:
    assert memory.pressure(make_evidence(make_samples(150, memory_usage_percent=85.0))).status == "warning"


def test_unknown_swap_is_stated_and_usage_alone_decides() -> None:
    samples = make_samples(150, memory_usage_percent=95.0, swap_in_mb_s=None)

    result = memory.pressure(make_evidence(samples))

    # Cannot confirm thrashing, so never critical; the gap in evidence is visible.
    assert result.status == "warning"
    assert check(result, "swap_in.active_fraction").passed is None
    assert "could not be checked" in result.summary


def test_old_agent_memory_pressure_still_judged_on_usage() -> None:
    # memory_usage_percent existed before Phase 1, so this rule works with old agents.
    result = memory.pressure(make_evidence([make_sample(i, old_agent=True) for i in range(150)]))

    assert result.status == "ok"


def test_pressure_with_no_samples_is_unknown() -> None:
    assert memory.pressure(make_evidence([])).status == "unknown"


# --- memory.swap -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("overrides", "status", "title"),
    [
        ({"swap_in_mb_s": 1.5, "swap_used_gb": 1.0}, "critical", "Heavy swapping"),
        ({"swap_in_mb_s": lambda i: 0.5 if i % 3 == 0 else 0.0, "swap_used_gb": 1.0}, "warning", "Ongoing swap activity"),
        ({"swap_used_gb": 0.5}, "info", "Swap holds idle pages"),
        ({}, "ok", "Swap unused"),
    ],
)
def test_swap_levels(overrides, status, title) -> None:
    result = memory.swap(make_evidence(make_samples(150, **overrides)))

    assert (result.status, result.title) == (status, title)


def test_swap_activity_threshold_boundary() -> None:
    # Active in exactly 25% of samples (every 4th sample, starting at the first).
    active = make_samples(148, swap_in_mb_s=lambda i: 0.2 if i % 4 == 0 else 0.0)

    assert memory.swap(make_evidence(active)).status == "warning"


def test_no_swap_configured_is_info() -> None:
    result = memory.swap(make_evidence(make_samples(150, swap_total_gb=0.0, swap_usage_percent=None)))

    assert (result.status, result.title) == ("info", "No swap configured")
    assert "OOM killer" in result.summary


def test_swap_configured_but_activity_unknown_is_unknown_not_ok() -> None:
    result = memory.swap(make_evidence(make_samples(150, swap_in_mb_s=None, swap_out_mb_s=None)))

    assert result.status == "unknown"
    assert result.summary.startswith("2.00 GB of swap is configured, but no swap activity data")


@pytest.mark.parametrize("evidence_samples", [[], [make_sample(i, old_agent=True) for i in range(150)]])
def test_swap_without_data_is_unknown(evidence_samples) -> None:
    assert memory.swap(make_evidence(evidence_samples)).status == "unknown"
