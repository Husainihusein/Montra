"""Disk rules: space, inodes, I/O activity and whether disk I/O explains CPU iowait.

All disk metrics describe the filesystem at the snapshot's disk_path (/) and the block
device holding it (disk_device). Evidence references name both, so lessons can show
commands for the right device (e.g. `iostat -x 1 sdd`, `df -h /`, `df -i /`).
"""

import statistics

from app.investigations.evidence import EvidenceBundle, Point, Series
from app.investigations.rules.common import (
    RuleSpec,
    fmt,
    pct,
    peak_ref,
    refs,
    require,
    rounded,
    series_observations,
    series_ref,
    sufficiency_check,
    unknown_result,
    value_check,
    window_ref,
)
from app.investigations.schemas import Check, EvidenceRef, Observation, RuleResult
from app.thresholds import THRESHOLDS, status_for


def _device_ref(evidence: EvidenceBundle) -> EvidenceRef | None:
    latest = evidence.latest
    if latest is None:
        return None
    return EvidenceRef(kind="device", name=latest.disk_device, path=latest.disk_path, note="filesystem and its block device")


def _subject(evidence: EvidenceBundle) -> str:
    latest = evidence.latest
    device = f" on {latest.disk_device}" if latest and latest.disk_device else ""
    return f"{latest.disk_path if latest else '/'}{device}"


def _combine(first: Series, second: Series, metric: str) -> Series:
    """Per-snapshot sum of two series (e.g. read + write IOPS), where both are known."""
    second_by_id = {point.snapshot_id: point.value for point in second.points}
    return Series(
        metric,
        tuple(
            Point(point.snapshot_id, point.timestamp, point.value + second_by_id[point.snapshot_id])
            for point in first.points
            if point.snapshot_id in second_by_id
        ),
    )


def space(evidence: EvidenceBundle) -> RuleResult:
    """Disk space, judged with the dashboard's thresholds on the latest value."""
    usage = evidence.series("disk_usage_percent")
    unknown, sufficient = require(evidence, usage, "disk usage", "Disk space unknown")
    if unknown:
        return unknown

    threshold = THRESHOLDS.disk
    latest_usage = usage.latest.value
    latest = evidence.latest
    status = status_for("disk", latest_usage)
    observations = [
        *series_observations(usage, "Disk usage", "%", ("latest", "max")),
        Observation(key="disk_free_gb.latest", metric="disk_free_gb", label="Free space (latest)", value=rounded(latest.disk_free_gb), unit="GB", aggregation="latest"),
        Observation(key="disk_total_gb.latest", metric="disk_total_gb", label="Filesystem size", value=rounded(latest.disk_total_gb), unit="GB", aggregation="latest"),
    ]
    reasoning = [
        sufficient,
        value_check("disk_usage.latest_critical", f"Latest disk usage >= {threshold.critical:g}%", usage.metric, latest_usage, ">=", threshold.critical),
        value_check("disk_usage.latest_warning", f"Latest disk usage >= {threshold.warning:g}%", usage.metric, latest_usage, ">=", threshold.warning),
    ]

    # Growth is an observation only: short windows are too noisy to drive severity.
    growth_text = ""
    if evidence.window_minutes >= evidence.limits.disk_growth_min_window_minutes:
        slope = evidence.series("disk_used_gb").slope_per_hour()
        observations.append(
            Observation(key="disk_used_gb.growth_per_hour", metric="disk_used_gb", label="Growth rate", value=rounded(slope, 3), unit="GB/h", aggregation="rate")
        )
        if slope is not None and slope > 0:
            hours_to_full = latest.disk_free_gb / slope
            observations.append(
                Observation(key="disk_free_gb.hours_to_full", metric="disk_free_gb", label="Time until full at this rate", value=rounded(hours_to_full, 1), unit="h")
            )
            growth_text = f" It grew by {fmt(slope, ' GB/h', 2)}; at that rate it would be full in about {fmt(hours_to_full, ' hours')}."

    stats = f"{_subject(evidence)} is {fmt(latest_usage, '%')} full ({fmt(latest.disk_free_gb, ' GB')} free of {fmt(latest.disk_total_gb, ' GB')})."
    title = {"critical": "Disk almost full", "warning": "Disk filling up", "ok": "Disk space sufficient"}[status]
    return RuleResult(
        status=status, title=title, summary=stats + growth_text,
        observations=observations, reasoning=reasoning,
        evidence_refs=refs(series_ref(evidence, usage), _device_ref(evidence)),
    )


def inodes(evidence: EvidenceBundle) -> RuleResult:
    """Inode exhaustion: no new files can be created even if space remains."""
    usage = evidence.series("disk_inodes_usage_percent")
    sufficiency = evidence.series_sufficiency(usage, "inode")
    sufficient = sufficiency_check(usage.metric, sufficiency, evidence)
    if not sufficiency.enough:
        # If other Phase 1 metrics are present, the agent is new: the filesystem doesn't report inodes.
        new_agent = evidence.series_sufficiency(evidence.series("load_1"), "load").enough
        reason = (
            "This filesystem does not report inode counts (common for btrfs and many network or FUSE filesystems)."
            if new_agent and usage.available == 0 else sufficiency.reason
        )
        return unknown_result(
            "Inode usage unknown", reason, [sufficient], evidence_refs=refs(window_ref(evidence), _device_ref(evidence))
        )

    limits = evidence.limits.inodes_percent
    latest = usage.latest.value
    total = evidence.series("disk_inodes_total").latest
    used = evidence.series("disk_inodes_used").latest
    critical = value_check("inodes.latest_critical", f"Latest inode usage >= {limits.critical:g}%", usage.metric, latest, ">=", limits.critical)
    warning = value_check("inodes.latest_warning", f"Latest inode usage >= {limits.warning:g}%", usage.metric, latest, ">=", limits.warning)
    stats = (
        f"{fmt(int(used.value) if used else None)} of {fmt(int(total.value) if total else None)} inodes are used "
        f"({fmt(latest, '%', 2)}) on {_subject(evidence)}."
    )

    if critical.passed or warning.passed:
        status = "critical" if critical.passed else "warning"
        title = "Running out of inodes"
        summary = (
            f"{stats} Each file and directory needs an inode; when they run out, creating files fails "
            "with \"No space left on device\" even though free space remains. Usually caused by huge "
            "numbers of small files (caches, sessions, mail queues)."
        )
    else:
        status, title = "ok", "Inodes sufficient"
        summary = f"{stats} Plenty of inodes remain for new files."

    return RuleResult(
        status=status, title=title, summary=summary,
        observations=[
            *series_observations(usage, "Inode usage", "%", ("latest", "max")),
            Observation(key="disk_inodes_used.latest", metric="disk_inodes_used", label="Inodes used", value=int(used.value) if used else None, unit="inodes", aggregation="latest"),
            Observation(key="disk_inodes_total.latest", metric="disk_inodes_total", label="Inodes total", value=int(total.value) if total else None, unit="inodes", aggregation="latest"),
        ],
        reasoning=[sufficient, critical, warning],
        evidence_refs=refs(series_ref(evidence, usage), _device_ref(evidence)),
    )


def io_activity(evidence: EvidenceBundle) -> RuleResult:
    """How busy the root device was. Never a warning on its own: see the summary."""
    read_iops = evidence.series("disk_read_iops")
    unknown, sufficient = require(evidence, read_iops, "disk I/O", "Disk I/O unknown")
    if unknown:
        return unknown

    limits = evidence.limits
    write_iops = evidence.series("disk_write_iops")
    read_mb = evidence.series("disk_read_mb_s")
    write_mb = evidence.series("disk_write_mb_s")
    iops = _combine(read_iops, write_iops, "disk_iops")
    throughput = _combine(read_mb, write_mb, "disk_mb_s")
    notable_mb = value_check("disk_io.mean_mb_s", f"Average throughput >= {limits.disk_notable_mb_s:g} MB/s", "disk_mb_s", throughput.mean, ">=", limits.disk_notable_mb_s)
    notable_iops = value_check("disk_io.mean_iops", f"Average IOPS >= {limits.disk_notable_iops:g}", "disk_iops", iops.mean, ">=", limits.disk_notable_iops)
    read_share = (read_mb.mean or 0) / throughput.mean if throughput.mean else None
    stats = (
        f"{_subject(evidence)} averaged {fmt(throughput.mean, ' MB/s', 2)} ({fmt(iops.mean, ' IOPS')}), peaking at "
        f"{fmt(throughput.maximum, ' MB/s', 2)} and {fmt(iops.maximum, ' IOPS')}"
    )
    mix = f"; {pct(read_share)} of the data was reads" if read_share is not None else ""
    caveat = (
        " Montra does not know this device's capacity (an HDD manages ~150 IOPS, an NVMe SSD "
        "hundreds of thousands), so activity alone is not judged as a problem."
    )

    if notable_mb.passed or notable_iops.passed:
        status, title = "info", "Heavy disk I/O"
        summary = f"{stats}{mix}.{caveat} See the iowait correlation finding for its impact."
    else:
        status, title = "ok", "Disk I/O light"
        summary = f"{stats}{mix}.{caveat}"

    return RuleResult(
        status=status, title=title, summary=summary,
        observations=[
            *series_observations(throughput, "Total throughput", "MB/s", ("mean", "p95", "max")),
            *series_observations(iops, "Total IOPS", "IOPS", ("mean", "p95", "max")),
            *series_observations(read_mb, "Read throughput", "MB/s", ("mean", "max")),
            *series_observations(write_mb, "Write throughput", "MB/s", ("mean", "max")),
            Observation(key="disk_io.read_share", metric="disk_read_mb_s", label="Share of data read", value=rounded(read_share, 3), unit="fraction", aggregation="fraction"),
        ],
        reasoning=[sufficient, notable_mb, notable_iops],
        evidence_refs=refs(series_ref(evidence, read_iops), series_ref(evidence, write_iops), peak_ref(iops), _device_ref(evidence)),
    )


def iowait_correlation(evidence: EvidenceBundle) -> RuleResult:
    """When iowait is high, is the root device the likely bottleneck?

    The finding states a likely bottleneck, never a confirmed cause: correlation in time
    does not prove one causes the other, and Montra only measures the root device.
    """
    limits = evidence.limits
    iowait = evidence.series("cpu_iowait_percent")
    unknown, sufficient = require(evidence, iowait, "iowait", "Disk and iowait correlation unknown")
    if unknown:
        return unknown

    elevated = value_check(
        "iowait.mean_warning", f"Average iowait >= {limits.iowait_percent.warning:g}%",
        iowait.metric, iowait.mean, ">=", limits.iowait_percent.warning,
    )
    if not elevated.passed:
        return RuleResult(
            status="ok", title="No I/O bottleneck indicated",
            summary=f"iowait averaged {fmt(iowait.mean, '%')}, so the CPUs were not held back waiting for storage.",
            observations=series_observations(iowait, "iowait", "%", ("mean", "p95")),
            reasoning=[sufficient, elevated],
            evidence_refs=refs(series_ref(evidence, iowait)),
        )

    # Pair samples where both iowait and disk IOPS are known.
    iops = _combine(evidence.series("disk_read_iops"), evidence.series("disk_write_iops"), "disk_iops")
    throughput = _combine(evidence.series("disk_read_mb_s"), evidence.series("disk_write_mb_s"), "disk_mb_s")
    iops_by_id = {point.snapshot_id: point.value for point in iops.points}
    pairs = [(point.value, iops_by_id[point.snapshot_id]) for point in iowait.points if point.snapshot_id in iops_by_id]
    paired = value_check(
        "correlation.paired_samples", f"At least {limits.min_paired_samples} samples with both iowait and disk I/O",
        None, len(pairs), ">=", limits.min_paired_samples,
    )
    observations = [
        *series_observations(iowait, "iowait", "%", ("mean", "p95")),
        Observation(key="correlation.paired_samples", label="Samples with both iowait and disk I/O", value=len(pairs), unit="samples", aggregation="count"),
    ]
    base_refs = refs(series_ref(evidence, iowait), series_ref(evidence, iops), _device_ref(evidence))
    if not paired.passed:
        return unknown_result(
            "Disk and iowait correlation unknown",
            f"iowait averaged {fmt(iowait.mean, '%')}, but only {len(pairs)} samples also have disk I/O data "
            f"for {_subject(evidence)}; at least {limits.min_paired_samples} are needed to compare them.",
            [sufficient, elevated, paired], observations, base_refs,
        )

    iowait_values = [pair[0] for pair in pairs]
    iops_values = [pair[1] for pair in pairs]
    try:
        correlation = statistics.correlation(iowait_values, iops_values)
    except statistics.StatisticsError:
        # One of the series is constant (e.g. iops always 0): correlation is undefined.
        correlation = None
    high = [value for wait, value in pairs if wait >= limits.iowait_percent.warning]
    low = [value for wait, value in pairs if wait < limits.iowait_percent.warning]
    high_mean = statistics.fmean(high) if high else None
    low_mean = statistics.fmean(low) if low else None
    busier_when_waiting = (
        high_mean is not None and low_mean is not None and high_mean > 0 and high_mean >= 1.5 * low_mean
    )

    notable = value_check(
        "disk_io.mean_iops_notable", f"Average IOPS >= {limits.disk_notable_iops:g} or throughput >= {limits.disk_notable_mb_s:g} MB/s",
        "disk_iops", iops.mean, ">=", limits.disk_notable_iops,
    )
    if not notable.passed and throughput.mean is not None and throughput.mean >= limits.disk_notable_mb_s:
        notable = notable.model_copy(update={"passed": True})
    strong = Check(
        id="correlation.coefficient",
        description=f"iowait and disk IOPS move together (correlation >= {limits.correlation_strong:g})",
        metric="disk_iops", operator=">=",
        value=None if correlation is None else round(correlation, 3),
        threshold=limits.correlation_strong,
        passed=None if correlation is None else correlation >= limits.correlation_strong,
    )
    grouped = Check(
        id="correlation.busier_when_waiting",
        description="Disk IOPS are at least 1.5x higher in high-iowait samples than in the others",
        metric="disk_iops", operator=">=",
        value=None if not (high_mean is not None and low_mean) else round(high_mean / low_mean, 3),
        threshold=1.5,
        passed=busier_when_waiting if (high and low) else None,
    )
    observations += [
        Observation(key="correlation.coefficient", metric="disk_iops", label="Correlation of iowait with disk IOPS", value=rounded(correlation, 3), aggregation="correlation"),
        Observation(key="disk_iops.mean_when_iowait_high", metric="disk_iops", label="Average IOPS in high-iowait samples", value=rounded(high_mean), unit="IOPS", aggregation="mean"),
        Observation(key="disk_iops.mean_when_iowait_low", metric="disk_iops", label="Average IOPS in other samples", value=rounded(low_mean), unit="IOPS", aggregation="mean"),
        *series_observations(iops, "Total IOPS", "IOPS", ("mean", "max")),
        *series_observations(throughput, "Total throughput", "MB/s", ("mean", "max")),
    ]
    reasoning = [sufficient, elevated, paired, notable, strong, grouped]
    correlation_text = (
        f"correlation {fmt(correlation, digits=2)}" if correlation is not None
        else "correlation undefined because one of the values never changed"
    )
    measured = (
        f"iowait averaged {fmt(iowait.mean, '%')} while {_subject(evidence)} averaged {fmt(iops.mean, ' IOPS')} "
        f"({correlation_text}; {len(pairs)} paired samples)"
    )

    if notable.passed or strong.passed or busier_when_waiting:
        status, title = "warning", "Disk is a likely I/O bottleneck"
        summary = (
            f"{measured}. The disk was busy when the CPUs were waiting, so it is a likely cause of the "
            "iowait. This is a correlation, not proof: confirm with per-device statistics."
        )
    else:
        status, title = "info", "iowait without matching root-disk activity"
        summary = (
            f"{measured}. The root device stayed quiet while the CPUs waited, so the waiting likely comes "
            "from storage Montra does not measure: another disk, network storage (NFS) or swap on another device."
        )
    return RuleResult(
        status=status, title=title, summary=summary,
        observations=observations, reasoning=reasoning,
        evidence_refs=refs(*base_refs, peak_ref(iowait)),
    )


RULES = (
    RuleSpec("disk.space", 1, "disk", "disk-space", space),
    RuleSpec("disk.inodes", 1, "disk", "inodes", inodes),
    RuleSpec("disk.io_activity", 1, "disk", "disk-io", io_activity),
    RuleSpec("disk.iowait_correlation", 1, "disk", "iowait-and-disk", iowait_correlation),
)
