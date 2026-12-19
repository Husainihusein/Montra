"""Memory rules: memory pressure and swap.

Montra's memory usage is psutil's percent, computed from *available* memory
((total - available) / total). Reclaimable page cache counts as available, so Linux using
spare RAM for cache never shows up as high usage here. That is the opposite of the "free"
column in `free -h`, which is often near zero on a healthy machine: a key learning point.
"""

from app.investigations.evidence import EvidenceBundle
from app.investigations.rules.common import (
    RuleSpec,
    fmt,
    fraction_observation,
    pct,
    peak_ref,
    refs,
    require,
    series_observations,
    series_ref,
    sufficiency_check,
    sustained_check,
    unknown_result,
    value_check,
)
from app.investigations.schemas import Check, RuleResult
from app.thresholds import THRESHOLDS


def _size(gb: float | None) -> str:
    """Swap amounts can be tiny: show MB or KB below 0.01 GB rather than "0.00 GB"."""
    if gb is None or gb == 0 or gb >= 0.01:
        return fmt(gb, " GB", 2)
    if gb * 1024 >= 0.01:
        return fmt(gb * 1024, " MB", 2)
    return fmt(gb * 1024 * 1024, " KB", 0)


def _swap_activity_check(evidence: EvidenceBundle) -> tuple[Check, bool]:
    """Whether swap-in was active often enough to count, and whether that is known."""
    limits = evidence.limits
    swap_in = evidence.series("swap_in_mb_s")
    known = evidence.series_sufficiency(swap_in, "swap activity").enough
    fraction = swap_in.fraction_at_or_above(limits.swap_active_mb_s) if known else None
    check = Check(
        id="swap_in.active_fraction",
        description=(
            f"Swap-in at or above {limits.swap_active_mb_s:g} MB/s in at least "
            f"{limits.swap_active_fraction:.0%} of samples"
        ),
        metric="swap_in_mb_s",
        operator=">=",
        value=None if fraction is None else round(fraction, 3),
        threshold=limits.swap_active_fraction,
        passed=None if fraction is None else fraction >= limits.swap_active_fraction,
    )
    return check, known


def pressure(evidence: EvidenceBundle) -> RuleResult:
    """Genuine memory pressure: little memory available, ideally confirmed by swapping."""
    usage = evidence.series("memory_usage_percent")
    unknown, sufficient = require(evidence, usage, "memory usage", "Memory pressure unknown")
    if unknown:
        return unknown

    threshold = THRESHOLDS.memory
    available = evidence.series("memory_available_gb")
    total = evidence.latest.memory_total_gb
    critical = sustained_check(evidence, usage, threshold.critical, "Memory usage %", "memory_usage.sustained_critical")
    warning = sustained_check(evidence, usage, threshold.warning, "Memory usage %", "memory_usage.sustained_warning")
    swapping, swap_known = _swap_activity_check(evidence)
    stats = (
        f"Memory usage averaged {fmt(usage.mean, '%')} (peak {fmt(usage.maximum, '%')}); as little as "
        f"{fmt(available.minimum, ' GB', 2)} of {fmt(total, ' GB', 2)} was available"
    )
    swap_text = (
        "" if swap_known else " Swap activity could not be checked, so this is judged on usage alone."
    )

    if critical.passed and swapping.passed:
        status, title = "critical", "Memory pressure with active swapping"
        summary = (
            f"{stats}. The kernel was also swapping pages back in, so programs were waiting for "
            "memory: genuine pressure that is hurting performance."
        )
    elif critical.passed or warning.passed:
        status = "warning"
        title = "Memory nearly exhausted" if critical.passed else "Memory usage high"
        not_thrashing = " There was no significant swap-in activity, so it is not thrashing yet." if swapping.passed is False else ""
        summary = f"{stats}. Little memory was left for new work.{not_thrashing}{swap_text}"
    else:
        status, title = "ok", "No memory pressure"
        summary = (
            f"{stats}. Montra measures usage from available memory, so page cache Linux can "
            "reclaim is not counted as used."
        )

    return RuleResult(
        status=status, title=title, summary=summary,
        observations=[
            *series_observations(usage, "Memory usage", "%"),
            *series_observations(available, "Available memory", "GB", ("min", "latest")),
            fraction_observation(usage, threshold.warning, f"Share of samples >= {threshold.warning:g}%"),
        ],
        reasoning=[sufficient, critical, warning, swapping],
        evidence_refs=refs(
            series_ref(evidence, usage), peak_ref(usage), series_ref(evidence, evidence.series("swap_in_mb_s"))
        ),
    )


def swap(evidence: EvidenceBundle) -> RuleResult:
    """Swap configuration, usage and, most importantly, activity."""
    total = evidence.series("swap_total_gb")
    unknown, sufficient = require(evidence, total, "swap size", "Swap unknown")
    if unknown:
        return unknown

    limits = evidence.limits
    used = evidence.series("swap_used_gb")
    swap_in = evidence.series("swap_in_mb_s")
    swap_out = evidence.series("swap_out_mb_s")
    total_gb = total.latest.value
    configured = value_check("swap_total.configured", "Swap space is configured", "swap_total_gb", total_gb, ">", 0)
    observations = [
        *series_observations(total, "Swap size", "GB", ("latest",)),
        # 6 decimals of a GB is about 1 KB, so a small non-zero amount stays visible.
        *series_observations(used, "Swap used", "GB", ("max", "latest"), digits=6),
        *series_observations(evidence.series("swap_usage_percent"), "Swap usage", "%", ("max", "latest"), digits=4),
    ]

    if not configured.passed:
        return RuleResult(
            status="info", title="No swap configured",
            summary=(
                "This machine has no swap space. That avoids slow swapping, but leaves no buffer: "
                "when memory runs out, the kernel's OOM killer ends a process instead."
            ),
            observations=observations, reasoning=[sufficient, configured],
            evidence_refs=refs(series_ref(evidence, total)),
        )

    activity_unknown, activity_sufficient = require(evidence, swap_in, "swap activity", "Swap activity unknown")
    if activity_unknown:
        return unknown_result(
            "Swap activity unknown",
            f"{fmt(total_gb, ' GB', 2)} of swap is configured, but "
            + activity_unknown.summary[0].lower() + activity_unknown.summary[1:],
            [sufficient, configured, activity_sufficient],
            observations,
            refs(series_ref(evidence, total)),
        )

    critical = value_check(
        "swap_in.mean_critical", f"Average swap-in >= {limits.swap_in_critical_mb_s:g} MB/s",
        swap_in.metric, swap_in.mean, ">=", limits.swap_in_critical_mb_s,
    )
    active_fraction = swap_in.fraction_at_or_above(limits.swap_active_mb_s)
    active = value_check(
        "swap_in.active_fraction",
        f"Swap-in at or above {limits.swap_active_mb_s:g} MB/s in at least {limits.swap_active_fraction:.0%} of samples",
        swap_in.metric, active_fraction, ">=", limits.swap_active_fraction,
    )
    # v2: swap usage needs the same evidence as any other metric. Without it, "swap unused"
    # would be a guess (v1 reported ok "Swap unused" when usage was missing). Heavy or ongoing
    # swap-in is still judged, because it does not depend on usage.
    usage_sufficiency = evidence.series_sufficiency(used, "swap usage")
    usage_sufficient = sufficiency_check(used.metric, usage_sufficiency, evidence)
    in_use = value_check(
        "swap_used.nonzero", "Some swap is in use", "swap_used_gb",
        used.maximum if usage_sufficiency.enough else None, ">", 0,
    )
    activity = f"swap-in averaged {fmt(swap_in.mean, ' MB/s', 3)} and was active in {pct(active_fraction)} of samples"

    if critical.passed:
        status, title = "critical", "Heavy swapping"
        summary = f"Pages were constantly read back from swap: {activity}. Programs repeatedly waited on disk for memory (thrashing)."
    elif active.passed:
        status, title = "warning", "Ongoing swap activity"
        summary = f"The kernel kept reading pages back from swap: {activity}. Memory is tight enough to slow programs down."
    elif not usage_sufficiency.enough:
        status, title = "unknown", "Swap usage unknown"
        summary = (
            f"There was no harmful swapping ({activity}), but swap usage could not be judged: "
            f"{usage_sufficiency.reason} Montra cannot tell whether swap holds idle pages or is unused."
        )
    elif in_use.passed:
        status, title = "info", "Swap holds idle pages"
        summary = (
            f"{_size(used.latest.value)} of swap is in use, but {activity}. Idle pages parked in swap "
            "are harmless: what hurts is reading them back, and that is rare here."
        )
    else:
        status, title = "ok", "Swap unused"
        summary = f"No swap was in use and {activity}."

    return RuleResult(
        status=status, title=title, summary=summary,
        observations=[
            *observations,
            *series_observations(swap_in, "Swap-in rate", "MB/s", ("mean", "max")),
            *series_observations(swap_out, "Swap-out rate", "MB/s", ("mean", "max")),
            fraction_observation(swap_in, limits.swap_active_mb_s, f"Share of samples with swap-in >= {limits.swap_active_mb_s:g} MB/s"),
        ],
        reasoning=[sufficient, configured, activity_sufficient, critical, active, usage_sufficient, in_use],
        evidence_refs=refs(series_ref(evidence, swap_in), peak_ref(swap_in), series_ref(evidence, used)),
    )


RULES = (
    RuleSpec("memory.pressure", 1, "memory", "linux-memory", pressure),
    RuleSpec("memory.swap", 2, "memory", "swap", swap),
)
