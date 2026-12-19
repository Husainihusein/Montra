"""Disk rules on synthetic evidence (no database)."""

import pytest

from app.investigations.rules import disk
from investigation_factories import make_evidence, make_sample, make_samples


def check(result, check_id):
    return next(c for c in result.reasoning if c.id == check_id)


def observation(result, key):
    return next(o for o in result.observations if o.key == key)


# --- disk.space --------------------------------------------------------------------


@pytest.mark.parametrize(("usage", "status"), [(95.0, "critical"), (90.0, "critical"), (80.0, "warning"), (79.9, "ok")])
def test_space_uses_dashboard_thresholds_on_latest_value(usage, status) -> None:
    samples = make_samples(150, disk_usage_percent=lambda i: usage if i == 149 else 40.0)

    assert disk.space(make_evidence(samples)).status == status


def test_space_names_path_and_device() -> None:
    result = disk.space(make_evidence(make_samples(150)))

    device = next(ref for ref in result.evidence_refs if ref.kind == "device")
    assert (device.name, device.path) == ("sdd", "/")
    assert result.summary.startswith("/ on sdd is 40.0% full")


def test_growth_is_only_observed_for_long_windows() -> None:
    short = disk.space(make_evidence(make_samples(150, disk_used_gb=lambda i: 40 + 0.01 * i)))
    assert all(o.key != "disk_used_gb.growth_per_hour" for o in short.observations)

    # 30-minute window, +6 GB/hour, 60 GB free -> about 10 hours to full. Still "ok":
    # growth never drives severity.
    long = disk.space(make_evidence(make_samples(300, disk_used_gb=lambda i: 40 + 0.01 * i), minutes=30))
    assert observation(long, "disk_used_gb.growth_per_hour").value == pytest.approx(6.0)
    assert observation(long, "disk_free_gb.hours_to_full").value == pytest.approx(10.0)
    assert long.status == "ok"


def test_space_with_no_samples_is_unknown() -> None:
    assert disk.space(make_evidence([])).status == "unknown"


# --- disk.inodes -------------------------------------------------------------------


@pytest.mark.parametrize(("usage", "status"), [(92.0, "critical"), (80.0, "warning"), (10.0, "ok")])
def test_inode_levels(usage, status) -> None:
    result = disk.inodes(make_evidence(make_samples(150, disk_inodes_usage_percent=usage)))

    assert result.status == status
    if status != "ok":
        assert "No space left on device" in result.summary


def test_filesystem_without_inodes_is_unknown_with_its_reason() -> None:
    samples = make_samples(150, disk_inodes_total=None, disk_inodes_used=None, disk_inodes_usage_percent=None)

    result = disk.inodes(make_evidence(samples))

    assert result.status == "unknown"
    assert "does not report inode counts" in result.summary


def test_old_agent_inodes_unknown_says_no_data() -> None:
    result = disk.inodes(make_evidence([make_sample(i, old_agent=True) for i in range(150)]))

    assert result.status == "unknown"
    assert result.summary.startswith("No inode data")


# --- disk.io_activity --------------------------------------------------------------


def test_light_io_is_ok_and_explains_no_absolute_judgement() -> None:
    result = disk.io_activity(make_evidence(make_samples(150)))

    assert result.status == "ok"
    assert "does not know this device's capacity" in result.summary
    assert observation(result, "disk_iops.mean").value == 10.0


@pytest.mark.parametrize("overrides", [{"disk_read_mb_s": 60.0}, {"disk_write_iops": 400.0}])
def test_heavy_io_is_info_never_a_warning(overrides) -> None:
    assert disk.io_activity(make_evidence(make_samples(150, **overrides))).status == "info"


def test_io_activity_without_data_is_unknown() -> None:
    samples = make_samples(150, disk_read_iops=None, disk_write_iops=None, disk_read_mb_s=None, disk_write_mb_s=None)

    assert disk.io_activity(make_evidence(samples)).status == "unknown"


# --- disk.iowait_correlation -------------------------------------------------------


def test_low_iowait_needs_no_correlation() -> None:
    result = disk.iowait_correlation(make_evidence(make_samples(150)))

    assert (result.status, result.title) == ("ok", "No I/O bottleneck indicated")


def test_iowait_with_busy_disk_is_a_likely_bottleneck_not_a_confirmed_cause() -> None:
    samples = make_samples(150, cpu_iowait_percent=20.0, disk_read_iops=500.0, disk_read_mb_s=80.0)

    result = disk.iowait_correlation(make_evidence(samples))

    assert (result.status, result.title) == ("warning", "Disk is a likely I/O bottleneck")
    assert "likely cause" in result.summary
    assert "correlation, not proof" in result.summary
    assert "cause of" not in result.title.lower()
    # Constant values: correlation undefined, recorded as an unevaluated check, not an error.
    assert check(result, "correlation.coefficient").passed is None
    assert observation(result, "correlation.coefficient").value is None
    assert "never changed" in result.summary


def test_iowait_moving_with_moderate_disk_io_is_detected_by_correlation() -> None:
    # Below the "notable" level, but iowait and IOPS rise and fall together.
    samples = make_samples(
        150,
        cpu_iowait_percent=lambda i: 25.0 if i % 2 else 5.0,
        disk_read_iops=lambda i: 120.0 if i % 2 else 10.0,
    )

    result = disk.iowait_correlation(make_evidence(samples))

    assert result.status == "warning"
    assert check(result, "correlation.coefficient").value == pytest.approx(1.0)
    assert check(result, "correlation.busier_when_waiting").passed is True
    assert observation(result, "disk_iops.mean_when_iowait_high").value == pytest.approx(125.0)


def test_iowait_with_quiet_root_disk_points_elsewhere() -> None:
    samples = make_samples(150, cpu_iowait_percent=lambda i: 20.0 + (i % 3), disk_read_iops=lambda i: 2.0 + (i % 2))

    result = disk.iowait_correlation(make_evidence(samples))

    assert result.status == "info"
    assert "Montra does not measure" in result.summary


def test_insufficient_paired_samples_is_unknown() -> None:
    # iowait is complete, but only 5 samples have disk I/O.
    samples = make_samples(150, cpu_iowait_percent=20.0, disk_read_iops=lambda i: 500.0 if i < 5 else None)

    result = disk.iowait_correlation(make_evidence(samples))

    assert result.status == "unknown"
    assert check(result, "correlation.paired_samples").value == 5
    assert "only 5 samples" in result.summary


def test_correlation_without_any_disk_data_is_unknown() -> None:
    samples = make_samples(150, cpu_iowait_percent=20.0, disk_read_iops=None, disk_write_iops=None)

    assert disk.iowait_correlation(make_evidence(samples)).status == "unknown"


def test_correlation_without_iowait_data_is_unknown() -> None:
    assert disk.iowait_correlation(make_evidence([make_sample(i, old_agent=True) for i in range(150)])).status == "unknown"


def test_all_high_iowait_samples_leave_group_comparison_unevaluated() -> None:
    samples = make_samples(150, cpu_iowait_percent=30.0, disk_read_iops=lambda i: float(i % 7))

    result = disk.iowait_correlation(make_evidence(samples))

    # No low-iowait samples to compare with: unknown, not False.
    assert check(result, "correlation.busier_when_waiting").passed is None
