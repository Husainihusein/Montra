"""Building blocks shared by the investigation rules.

A rule is a pure function EvidenceBundle -> RuleResult, registered with a RuleSpec. Rules
never read each other's results: a rule that correlates two areas (e.g. iowait and disk I/O)
reads both from the evidence itself, so rules can run in any order and be tested alone.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from app.investigations.evidence import EvidenceBundle, Series, Sufficiency
from app.investigations.schemas import (
    STATUS_ORDER,
    Category,
    Check,
    EvidenceRef,
    Observation,
    RuleResult,
    Status,
)


@dataclass(frozen=True)
class RuleSpec:
    rule_id: str
    # Bump when a rule's logic or wording changes, so stored findings stay explainable.
    version: int
    category: Category
    # Key of the lesson explaining this finding and its read-only Linux commands (Phase 3).
    lesson_key: str
    evaluate: Callable[[EvidenceBundle], RuleResult]


def worst(statuses: Iterable[Status]) -> Status:
    """The most severe status. unknown only wins if there is nothing else."""
    statuses = list(statuses)
    known = [status for status in statuses if status != "unknown"]
    if not known:
        return "unknown"
    return min(known, key=STATUS_ORDER.index)


def fmt(value: float | int | None, unit: str = "", digits: int = 1) -> str:
    """Format a number for summaries; None reads as "unknown", never as 0."""
    if value is None:
        return "unknown"
    if isinstance(value, int):
        return f"{value:,}{unit}"
    return f"{value:,.{digits}f}{unit}"


def pct(fraction: float | None) -> str:
    return "unknown" if fraction is None else f"{fraction:.0%}"


def rounded(value: float | None, digits: int = 2) -> float | None:
    return None if value is None else round(value, digits)


# --- Evidence sufficiency ---------------------------------------------------------


def sufficiency_check(metric: str, sufficiency: Sufficiency, evidence: EvidenceBundle) -> Check:
    """The check recording whether a metric had enough values to be judged."""
    return Check(
        id=f"{metric}.sufficient",
        description=(
            f"At least {evidence.limits.min_samples} values covering at least "
            f"{evidence.limits.min_coverage:.0%} of the {sufficiency.expected} expected samples"
        ),
        metric=metric,
        operator=">=",
        value=sufficiency.available,
        threshold=max(
            evidence.limits.min_samples,
            int(evidence.limits.min_coverage * sufficiency.expected + 0.999),
        ),
        passed=sufficiency.enough,
    )


def unknown_result(
    title: str,
    reason: str,
    reasoning: Iterable[Check] = (),
    observations: Iterable[Observation] = (),
    evidence_refs: Iterable[EvidenceRef] = (),
) -> RuleResult:
    """A finding that could not be judged. Its reasoning says exactly why."""
    return RuleResult(
        status="unknown",
        title=title,
        summary=reason,
        observations=list(observations),
        reasoning=list(reasoning),
        evidence_refs=list(evidence_refs),
    )


def require(
    evidence: EvidenceBundle, series: Series, label: str, title: str
) -> tuple[RuleResult | None, Check]:
    """Check a series has enough evidence. Returns (unknown result or None, the check)."""
    sufficiency = evidence.series_sufficiency(series, label)
    check = sufficiency_check(series.metric, sufficiency, evidence)
    if sufficiency.enough:
        return None, check
    return unknown_result(title, sufficiency.reason, [check], evidence_refs=[window_ref(evidence)]), check


# --- Observations -----------------------------------------------------------------


def series_observations(
    series: Series,
    label: str,
    unit: str | None,
    aggregations: Iterable[str] = ("mean", "p95", "max", "latest"),
    digits: int = 2,
) -> list[Observation]:
    """Standard summary statistics of a series as observations."""
    values = {
        "mean": series.mean,
        "p95": series.p95,
        "max": series.maximum,
        "min": series.minimum,
        "latest": series.latest.value if series.latest else None,
    }
    labels = {
        "mean": "average",
        "p95": "95th percentile",
        "max": "peak",
        "min": "lowest",
        "latest": "latest",
    }
    return [
        Observation(
            key=f"{series.metric}.{aggregation}",
            metric=series.metric,
            label=f"{label} ({labels[aggregation]})",
            value=rounded(values[aggregation], digits),
            unit=unit,
            aggregation=aggregation,
        )
        for aggregation in aggregations
    ]


def fraction_observation(series: Series, threshold: float, label: str) -> Observation:
    return Observation(
        key=f"{series.metric}.fraction_at_or_above_{threshold:g}",
        metric=series.metric,
        label=label,
        value=rounded(series.fraction_at_or_above(threshold), 3),
        unit="fraction",
        aggregation="fraction",
    )


# --- Checks -----------------------------------------------------------------------


def sustained_check(
    evidence: EvidenceBundle, series: Series, threshold: float, label: str, check_id: str
) -> Check:
    """"label >= threshold in at least sustained_fraction of the samples"."""
    fraction = series.fraction_at_or_above(threshold)
    required = evidence.limits.sustained_fraction
    return Check(
        id=check_id,
        description=f"{label} >= {threshold:g} in at least {required:.0%} of samples",
        metric=series.metric,
        operator=">=",
        value=rounded(fraction, 3),
        threshold=required,
        passed=None if fraction is None else fraction >= required,
    )


def value_check(
    check_id: str,
    description: str,
    metric: str | None,
    value: float | None,
    operator: str,
    threshold: float,
) -> Check:
    """A single comparison. passed is None when the value is unknown."""
    if value is None:
        passed = None
    else:
        passed = {
            ">=": value >= threshold,
            ">": value > threshold,
            "<=": value <= threshold,
            "<": value < threshold,
            "==": value == threshold,
        }[operator]
    return Check(
        id=check_id,
        description=description,
        metric=metric,
        operator=operator,
        value=rounded(value, 3),
        threshold=threshold,
        passed=passed,
    )


# --- Evidence references ----------------------------------------------------------


def window_ref(evidence: EvidenceBundle, note: str | None = None) -> EvidenceRef:
    return EvidenceRef(kind="window", start=evidence.window_start, end=evidence.window_end, note=note)


def series_ref(evidence: EvidenceBundle, series: Series) -> EvidenceRef:
    """The whole series over the window: what a chart of this finding would show."""
    return EvidenceRef(
        kind="series",
        metric=series.metric,
        start=evidence.window_start,
        end=evidence.window_end,
        value=series.available,
        note=f"{series.available} samples",
    )


def peak_ref(series: Series, note: str = "highest value in the window") -> EvidenceRef | None:
    """The snapshot with the worst value, to cite as the clearest example."""
    peak = series.peak
    if peak is None:
        return None
    return EvidenceRef(
        kind="snapshot",
        metric=series.metric,
        snapshot_id=peak.snapshot_id,
        timestamp=peak.timestamp,
        value=rounded(peak.value),
        note=note,
    )


def refs(*items: EvidenceRef | None) -> list[EvidenceRef]:
    return [item for item in items if item is not None]
