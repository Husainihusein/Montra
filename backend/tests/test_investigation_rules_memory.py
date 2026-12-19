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


# --- memory.swap v2: missing data stays unknown, never zero --------------------------


def test_missing_swap_usage_is_unknown_not_swap_unused() -> None:
    result = memory.swap(make_evidence(make_samples(150, swap_used_gb=None, swap_usage_percent=None)))

    assert (result.status, result.title) == ("unknown", "Swap usage unknown")
    assert "cannot tell whether swap holds idle pages or is unused" in result.summary
    checks = {check.id: check.passed for check in result.reasoning}
    assert checks["swap_used_gb.sufficient"] is False
    assert checks["swap_used.nonzero"] is None  # not evaluated, rather than "no swap in use"


def test_sparse_swap_usage_is_unknown() -> None:
    # 9 values: below the 10-sample minimum, even though they are all zero.
    result = memory.swap(make_evidence(make_samples(150, swap_used_gb=lambda i: 0.0 if i < 9 else None)))

    assert result.status == "unknown"
    assert "Only 9" in result.summary


@pytest.mark.parametrize(
    ("swap_in", "status"),
    [(1.5, "critical"), (lambda i: 0.5 if i % 3 == 0 else 0.0, "warning")],
)
def test_harmful_swapping_is_still_judged_when_usage_is_missing(swap_in, status) -> None:
    result = memory.swap(make_evidence(make_samples(150, swap_in_mb_s=swap_in, swap_used_gb=None)))

    assert result.status == status


def test_missing_swap_size_is_unknown() -> None:
    result = memory.swap(make_evidence(make_samples(150, swap_total_gb=None, swap_used_gb=None, swap_usage_percent=None)))

    assert (result.status, result.title) == ("unknown", "Swap unknown")
    assert result.summary.startswith("No swap size data")


def test_missing_swap_in_activity_is_unknown() -> None:
    result = memory.swap(make_evidence(make_samples(150, swap_in_mb_s=None)))

    assert (result.status, result.title) == ("unknown", "Swap activity unknown")


def test_valid_zero_usage_is_ok() -> None:
    result = memory.swap(make_evidence(make_samples(150, swap_used_gb=0.0, swap_in_mb_s=0.0)))

    assert (result.status, result.title) == ("ok", "Swap unused")
    assert {check.id: check.passed for check in result.reasoning}["swap_used.nonzero"] is False


def test_valid_nonzero_usage_is_info() -> None:
    result = memory.swap(make_evidence(make_samples(150, swap_used_gb=0.25, swap_in_mb_s=0.0)))

    assert (result.status, result.title) == ("info", "Swap holds idle pages")
    assert result.summary.startswith("0.25 GB of swap is in use")


def test_swap_checks_say_at_or_above_as_computed() -> None:
    result = memory.swap(make_evidence(make_samples(150)))
    active = next(check for check in result.reasoning if check.id == "swap_in.active_fraction")

    assert active.description.startswith("Swap-in at or above 0.1 MB/s")


def test_small_nonzero_swap_usage_is_info_and_displayed_in_mb() -> None:
    small = 495_616 / 1024**3  # 484 KiB
    result = memory.swap(make_evidence(make_samples(150, swap_used_gb=small, swap_usage_percent=0.0230789, swap_in_mb_s=0.0)))

    assert (result.status, result.title) == ("info", "Swap holds idle pages")
    assert result.summary.startswith("0.47 MB of swap is in use")
    observed = {o.key: o.value for o in result.observations}
    assert observed["swap_used_gb.latest"] == pytest.approx(0.000462)
    assert observed["swap_usage_percent.latest"] == pytest.approx(0.0231)


@pytest.mark.parametrize(
    ("used_gb", "shown"),
    [(0.25, "0.25 GB"), (2048 / 1024**3, "2 KB"), (5 / 1024, "5.00 MB")],
)
def test_swap_amounts_are_shown_in_a_readable_unit(used_gb, shown) -> None:
    result = memory.swap(make_evidence(make_samples(150, swap_used_gb=used_gb, swap_in_mb_s=0.0)))

    assert result.summary.startswith(f"{shown} of swap is in use")
