"""Evidence coverage: how complete the data behind this investigation is.

Not a health finding about the host (it is excluded from overall_status), but it explains
why other findings may be unknown, which is part of learning to read monitoring data.
"""

from app.investigations.evidence import EvidenceBundle
from app.investigations.rules.common import RuleSpec, fmt, pct, value_check, window_ref
from app.investigations.schemas import EvidenceRef, Observation, RuleResult

# Phase 1 metrics whose absence usually means an older agent or an unsupported platform.
TRACKED_METRICS = {
    "load_1": "load average",
    "cpu_iowait_percent": "CPU time breakdown",
    "swap_in_mb_s": "swap activity",
    "disk_read_iops": "disk I/O",
    "disk_inodes_usage_percent": "inode usage",
}

# Report the agent's interval as drifting when the observed median differs by this much.
INTERVAL_DRIFT = 0.5
MAX_GAP_REFS = 5


def evaluate(evidence: EvidenceBundle) -> RuleResult:
    limits = evidence.limits
    samples = len(evidence.samples)
    expected = evidence.expected_samples
    coverage = evidence.sample_coverage
    largest = evidence.largest_gap
    median = evidence.observed_median_interval_seconds

    metric_coverage = {metric: evidence.metric_coverage(metric) for metric in TRACKED_METRICS}
    interface_coverage = min(1.0, len(evidence.interface_samples) / expected)
    missing = [
        label for metric, label in TRACKED_METRICS.items() if metric_coverage[metric] < limits.min_coverage
    ]
    if interface_coverage < limits.min_coverage:
        missing.append("per-interface network counters")

    observations = [
        Observation(key="samples.count", label="Samples received", value=samples, unit="samples", aggregation="count"),
        Observation(key="samples.expected", label="Samples expected", value=expected, unit="samples", aggregation="count"),
        Observation(key="samples.coverage", label="Sample coverage", value=round(coverage, 3), unit="fraction", aggregation="fraction"),
        Observation(key="interval.expected", label="Expected interval", value=evidence.expected_interval_seconds, unit="s"),
        Observation(key="interval.observed_median", label="Observed median interval", value=median, unit="s"),
        Observation(key="gaps.count", label="Reporting gaps", value=len(evidence.gaps), unit="gaps", aggregation="count"),
        Observation(
            key="gaps.largest", label="Largest gap", value=round(largest.seconds, 1) if largest else None, unit="s", aggregation="max"
        ),
        Observation(key="gaps.total", label="Total time in gaps", value=round(evidence.total_gap_seconds, 1), unit="s", aggregation="total"),
        *(
            Observation(
                key=f"{metric}.coverage", metric=metric, label=f"Coverage: {label}",
                value=round(metric_coverage[metric], 3), unit="fraction", aggregation="fraction",
            )
            for metric, label in TRACKED_METRICS.items()
        ),
        Observation(
            key="network_interfaces.coverage", metric="network_interfaces",
            label="Coverage: per-interface network counters", value=round(interface_coverage, 3),
            unit="fraction", aggregation="fraction",
        ),
    ]
    reasoning = [
        value_check(
            "samples.coverage", f"Received at least {limits.min_coverage:.0%} of the expected samples",
            None, coverage, ">=", limits.min_coverage,
        ),
        value_check(
            "gaps.none", f"No stretch longer than {limits.gap_factor:g} x the expected interval without samples",
            None, len(evidence.gaps), "==", 0,
        ),
    ]
    gap_refs = [
        EvidenceRef(kind="window", start=gap.start, end=gap.end, value=round(gap.seconds, 1), note="no samples")
        for gap in sorted(evidence.gaps, key=lambda gap: gap.seconds, reverse=True)[:MAX_GAP_REFS]
    ]
    evidence_refs = [window_ref(evidence, "investigation window"), *gap_refs]

    if samples == 0:
        return RuleResult(
            status="warning",
            title="No samples in this window",
            summary=(
                f"Montra received no snapshots from {evidence.hostname} between the start and end "
                "of this window, so nothing about the host can be judged. Was the agent running?"
            ),
            observations=observations, reasoning=reasoning, evidence_refs=evidence_refs,
        )

    notes = []
    if missing:
        notes.append(
            "Not enough data for: " + ", ".join(missing) + ". The agent may be older than these "
            "metrics, or this system cannot provide them; related findings are unknown."
        )
    if median is not None and abs(median - evidence.expected_interval_seconds) > INTERVAL_DRIFT * evidence.expected_interval_seconds:
        notes.append(
            f"The agent reported about every {fmt(median, ' s')}, not every "
            f"{fmt(evidence.expected_interval_seconds, ' s')} as expected."
        )
    detail = " ".join(notes)

    base = (
        f"Received {samples:,} of about {expected:,} expected samples ({pct(coverage)}) at a "
        f"{fmt(evidence.expected_interval_seconds, ' s', 0)} interval."
    )
    if coverage < limits.min_coverage:
        status, title = "warning", "Sparse evidence"
        summary = f"{base} Much of the window has no data, so findings may be incomplete. {detail}"
    elif evidence.gaps or missing or detail:
        status = "info"
        title = "Evidence has gaps" if evidence.gaps else "Some metrics are missing"
        gap_text = (
            f" {len(evidence.gaps)} reporting gap(s); the largest lasted {fmt(largest.seconds, ' s', 0)}."
            if largest else ""
        )
        summary = f"{base}{gap_text} {detail}".strip()
    else:
        status, title = "ok", "Evidence is complete"
        summary = f"{base} No reporting gaps, and every metric Montra checks was present."
    return RuleResult(
        status=status, title=title, summary=summary,
        observations=observations, reasoning=reasoning, evidence_refs=evidence_refs,
    )


RULES = (RuleSpec("evidence.coverage", 1, "evidence", "evidence-coverage", evaluate),)
