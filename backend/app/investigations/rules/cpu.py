"""CPU rules: utilisation, load, iowait, user/system split and steal."""

from app.investigations.evidence import EvidenceBundle
from app.investigations.rules.common import (
    RuleSpec,
    fmt,
    fraction_observation,
    pct,
    peak_ref,
    refs,
    require,
    rounded,
    series_observations,
    series_ref,
    sustained_check,
    unknown_result,
    value_check,
)
from app.investigations.schemas import Observation, RuleResult
from app.thresholds import THRESHOLDS


def utilisation(evidence: EvidenceBundle) -> RuleResult:
    """Sustained CPU utilisation, judged with the dashboard's own thresholds."""
    series = evidence.series("cpu_usage_percent")
    unknown, sufficient = require(evidence, series, "CPU usage", "CPU utilisation unknown")
    if unknown:
        return unknown

    threshold = THRESHOLDS.cpu
    critical = sustained_check(evidence, series, threshold.critical, "CPU usage %", "cpu_usage.sustained_critical")
    warning = sustained_check(evidence, series, threshold.warning, "CPU usage %", "cpu_usage.sustained_warning")
    peak = value_check(
        "cpu_usage.peak_warning", f"Peak CPU usage >= {threshold.warning:g}%", series.metric,
        series.maximum, ">=", threshold.warning,
    )
    stats = f"averaged {fmt(series.mean, '%')}, 95th percentile {fmt(series.p95, '%')}, peak {fmt(series.maximum, '%')}"

    if critical.passed:
        status, title = "critical", "CPU saturated"
        summary = f"CPU usage was at or above {threshold.critical:g}% for {pct(critical.value)} of the window ({stats})."
    elif warning.passed:
        status, title = "warning", "CPU usage sustained high"
        summary = f"CPU usage was at or above {threshold.warning:g}% for {pct(warning.value)} of the window ({stats})."
    elif peak.passed:
        status, title = "info", "Brief CPU spikes"
        summary = (
            f"CPU usage {stats}. It reached {threshold.warning:g}% or more in {pct(warning.value)} of samples: "
            "spikes, not sustained load."
        )
    else:
        status, title = "ok", "CPU usage normal"
        summary = f"CPU usage {stats}, below the {threshold.warning:g}% warning level throughout."

    return RuleResult(
        status=status, title=title, summary=summary,
        observations=[
            *series_observations(series, "CPU usage", "%"),
            fraction_observation(series, threshold.warning, f"Share of samples >= {threshold.warning:g}%"),
            fraction_observation(series, threshold.critical, f"Share of samples >= {threshold.critical:g}%"),
        ],
        reasoning=[sufficient, critical, warning, peak],
        evidence_refs=refs(series_ref(evidence, series), peak_ref(series)),
    )


def load(evidence: EvidenceBundle) -> RuleResult:
    """Load average relative to the number of logical CPUs."""
    load_1 = evidence.series("load_1")
    unknown, sufficient = require(evidence, load_1, "load average", "Load average unknown")
    if unknown:
        return unknown

    limits = evidence.limits.load_per_core
    cores = evidence.latest.logical_cores
    if not cores or cores < 1:
        return unknown_result(
            "Load average unknown",
            "The number of logical CPUs is unknown, so load cannot be compared with capacity.",
            [sufficient],
        )
    per_core = load_1.map("load_1_per_core", lambda value: value / cores)
    critical = sustained_check(evidence, per_core, limits.critical, "1-minute load per logical CPU", "load.sustained_critical")
    warning = sustained_check(evidence, per_core, limits.warning, "1-minute load per logical CPU", "load.sustained_warning")

    cpu = evidence.series("cpu_usage_percent")
    cpu_busy = (cpu.fraction_at_or_above(THRESHOLDS.cpu.warning) or 0) >= evidence.limits.sustained_fraction
    load_15 = evidence.series("load_15").latest
    load_1_latest = load_1.latest.value
    if load_15 is None:
        trend = None
    elif load_1_latest > load_15.value * 1.2:
        trend = "rising"
    elif load_1_latest < load_15.value * 0.8:
        trend = "falling"
    else:
        trend = "steady"

    stats = (
        f"The 1-minute load averaged {fmt(load_1.mean, digits=2)} on {cores} logical CPUs "
        f"({fmt(per_core.mean, digits=2)} per CPU, peak {fmt(per_core.maximum, digits=2)})."
    )
    trend_text = f" Load is {trend} (latest 1-minute {fmt(load_1_latest, digits=2)} vs 15-minute {fmt(load_15.value, digits=2)})." if trend else ""
    waiting_text = (
        " CPU usage was not high at the same time, so tasks were mostly waiting rather than computing: "
        "on Linux, load also counts tasks blocked on I/O. Check iowait."
        if not cpu_busy else " CPU usage was high too, so tasks were queueing for CPU time."
    )

    if critical.passed:
        status, title = "critical", "Load far above CPU capacity"
        summary = f"{stats} Load stayed at or above {limits.critical:g}x the CPU count.{waiting_text}{trend_text}"
    elif warning.passed:
        status, title = "warning", "Load above CPU capacity"
        summary = f"{stats} Load stayed at or above the CPU count, so work was queueing.{waiting_text}{trend_text}"
    else:
        status, title = "ok", "Load within CPU capacity"
        summary = f"{stats} That is below one runnable or blocked task per logical CPU most of the time.{trend_text}"

    return RuleResult(
        status=status, title=title, summary=summary,
        observations=[
            Observation(key="logical_cores.latest", metric="logical_cores", label="Logical CPUs", value=cores, unit="cpus", aggregation="latest"),
            *series_observations(load_1, "1-minute load", None),
            *series_observations(per_core, "1-minute load per CPU", "per cpu", ("mean", "p95", "max")),
            Observation(key="load_15.latest", metric="load_15", label="15-minute load (latest)", value=rounded(load_15.value if load_15 else None), aggregation="latest"),
            Observation(key="load.trend", label="Load trend", value=trend),
        ],
        reasoning=[
            sufficient, critical, warning,
            sustained_check(evidence, cpu, THRESHOLDS.cpu.warning, "CPU usage %", "cpu_usage.sustained_warning"),
        ],
        evidence_refs=refs(series_ref(evidence, load_1), peak_ref(load_1), series_ref(evidence, cpu)),
    )


def iowait(evidence: EvidenceBundle) -> RuleResult:
    """Time the CPUs sat idle waiting for disk I/O."""
    series = evidence.series("cpu_iowait_percent")
    unknown, sufficient = require(evidence, series, "iowait", "iowait unknown")
    if unknown:
        return unknown

    limits = evidence.limits.iowait_percent
    critical = value_check("iowait.mean_critical", f"Average iowait >= {limits.critical:g}%", series.metric, series.mean, ">=", limits.critical)
    warning = value_check("iowait.mean_warning", f"Average iowait >= {limits.warning:g}%", series.metric, series.mean, ">=", limits.warning)
    bursts = value_check("iowait.p95_warning", f"95th percentile iowait >= {limits.warning:g}%", series.metric, series.p95, ">=", limits.warning)
    stats = f"iowait averaged {fmt(series.mean, '%')} (95th percentile {fmt(series.p95, '%')}, peak {fmt(series.maximum, '%')})"

    if critical.passed:
        status, title = "critical", "Severe I/O wait"
        summary = f"{stats}. The CPUs spent a large share of their time idle, waiting for storage: a likely I/O bottleneck."
    elif warning.passed:
        status, title = "warning", "High I/O wait"
        summary = f"{stats}. The CPUs often waited for storage, a possible I/O bottleneck."
    elif bursts.passed:
        status, title = "info", "I/O wait bursts"
        summary = f"{stats}. Mostly low, with short bursts of waiting for storage."
    else:
        status, title = "ok", "I/O wait low"
        summary = f"{stats}. The CPUs rarely waited for storage."

    return RuleResult(
        status=status, title=title, summary=summary,
        observations=series_observations(series, "iowait", "%"),
        reasoning=[sufficient, critical, warning, bursts],
        evidence_refs=refs(series_ref(evidence, series), peak_ref(series)),
    )


def time_split(evidence: EvidenceBundle) -> RuleResult:
    """Where busy CPU time went: applications (user) or the kernel (system)."""
    user = evidence.series("cpu_user_percent")
    system = evidence.series("cpu_system_percent")
    unknown, sufficient = require(evidence, user, "CPU time breakdown", "CPU time split unknown")
    if unknown:
        return unknown
    unknown, system_sufficient = require(evidence, system, "system CPU time", "CPU time split unknown")
    if unknown:
        return unknown

    cpu = evidence.series("cpu_usage_percent")
    busy = value_check(
        "cpu_usage.p95_warning", f"95th percentile CPU usage >= {THRESHOLDS.cpu.warning:g}% (busy enough to interpret)",
        cpu.metric, cpu.p95, ">=", THRESHOLDS.cpu.warning,
    )
    busy_time = (user.mean or 0) + (system.mean or 0)
    system_share = (system.mean or 0) / busy_time if busy_time > 0 else None
    kernel_heavy = value_check(
        "cpu_time.system_share", f"System time is at least {evidence.limits.kernel_heavy_share:.0%} of user + system time",
        "cpu_system_percent", system_share, ">=", evidence.limits.kernel_heavy_share,
    )
    split = f"user {fmt(user.mean, '%')}, system {fmt(system.mean, '%')} on average"

    if not busy.passed:
        status, title = "ok", "CPU not busy enough to interpret"
        summary = f"CPU time split: {split}. The CPU was not busy, so the split has no performance impact."
    elif kernel_heavy.passed:
        status, title = "info", "CPU time mostly in the kernel"
        summary = (
            f"CPU time split: {split}. The kernel used {pct(system_share)} of busy time: system calls, "
            "networking, context switches or memory management, rather than application code."
        )
    else:
        status, title = "info", "CPU time mostly in applications"
        summary = (
            f"CPU time split: {split}. Applications (user space) used most of the busy time "
            f"({pct(None if system_share is None else 1 - system_share)}): the work itself is computing."
        )

    return RuleResult(
        status=status, title=title, summary=summary,
        observations=[
            *series_observations(user, "User CPU time", "%", ("mean", "p95", "max")),
            *series_observations(system, "System CPU time", "%", ("mean", "p95", "max")),
            Observation(key="cpu_time.system_share", metric="cpu_system_percent", label="System share of busy time", value=rounded(system_share, 3), unit="fraction", aggregation="fraction"),
        ],
        reasoning=[sufficient, system_sufficient, busy, kernel_heavy],
        evidence_refs=refs(series_ref(evidence, user), series_ref(evidence, system)),
    )


def steal(evidence: EvidenceBundle) -> RuleResult:
    """CPU time a hypervisor gave to other virtual machines."""
    series = evidence.series("cpu_steal_percent")
    unknown, sufficient = require(evidence, series, "steal time", "CPU steal unknown")
    if unknown:
        return unknown

    limits = evidence.limits.steal_percent
    critical = value_check("steal.mean_critical", f"Average steal >= {limits.critical:g}%", series.metric, series.mean, ">=", limits.critical)
    warning = value_check("steal.mean_warning", f"Average steal >= {limits.warning:g}%", series.metric, series.mean, ">=", limits.warning)
    stats = f"Steal time averaged {fmt(series.mean, '%')} (peak {fmt(series.maximum, '%')})"

    if critical.passed or warning.passed:
        status = "critical" if critical.passed else "warning"
        title = "Hypervisor taking CPU time"
        summary = (
            f"{stats}. The hypervisor ran other virtual machines while this one wanted the CPU "
            "(a noisy neighbour or an oversubscribed host). The fix is outside this machine."
        )
    else:
        status, title = "ok", "No significant CPU steal"
        summary = (
            f"{stats}. Note that some hypervisors (WSL among them) never report steal, so a "
            "constant 0 can also mean it is not measured."
        )

    return RuleResult(
        status=status, title=title, summary=summary,
        observations=series_observations(series, "Steal time", "%"),
        reasoning=[sufficient, critical, warning],
        evidence_refs=refs(series_ref(evidence, series), peak_ref(series)),
    )


RULES = (
    RuleSpec("cpu.utilisation", 1, "cpu", "cpu-utilisation", utilisation),
    RuleSpec("cpu.load", 1, "cpu", "load-average", load),
    RuleSpec("cpu.iowait", 1, "cpu", "iowait", iowait),
    RuleSpec("cpu.time_split", 1, "cpu", "cpu-time-split", time_split),
    RuleSpec("cpu.steal", 1, "cpu", "cpu-steal", steal),
)
