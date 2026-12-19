"""Network rule: errors and dropped packets per interface.

Errors (corrupted or malformed frames) usually point to hardware, cabling, driver or duplex
problems. Drops (packets discarded, typically because a buffer was full) point to overload.
Evidence references name each interface so lessons can show `ip -s link show eth0` or
`ethtool -S eth0`.
"""

from dataclasses import dataclass

from app.investigations.evidence import EvidenceBundle
from app.investigations.rules.common import (
    RuleSpec,
    fmt,
    pct,
    sufficiency_check,
    unknown_result,
    value_check,
    window_ref,
    worst,
)
from app.investigations.schemas import STATUS_ORDER, EvidenceRef, Observation, RuleResult, Status


@dataclass
class InterfaceTotals:
    name: str
    intervals: int = 0  # sample intervals with known counts
    errors: int = 0
    drops: int = 0
    intervals_with_errors: int = 0
    intervals_with_drops: int = 0
    first_error_snapshot: int | None = None
    first_drop_snapshot: int | None = None

    def add(self, snapshot_id: int, errors: int | None, drops: int | None) -> None:
        if errors is None or drops is None:
            return
        self.intervals += 1
        self.errors += errors
        self.drops += drops
        if errors:
            self.intervals_with_errors += 1
            self.first_error_snapshot = self.first_error_snapshot or snapshot_id
        if drops:
            self.intervals_with_drops += 1
            self.first_drop_snapshot = self.first_drop_snapshot or snapshot_id

    def share(self, count: int) -> float | None:
        return count / self.intervals if self.intervals else None


def _total(*counts: int | None) -> int | None:
    """Sum of in/out counts; unknown if either direction is unknown."""
    return None if any(count is None for count in counts) else sum(counts)


def _interface_status(totals: InterfaceTotals, frequent: float) -> Status:
    if not totals.intervals:
        return "unknown"
    if (totals.share(totals.intervals_with_errors) or 0) >= frequent:
        return "critical"
    if totals.errors:
        return "warning"
    if (totals.share(totals.intervals_with_drops) or 0) >= frequent:
        return "warning"
    if totals.drops:
        return "info"
    return "ok"


def errors_drops(evidence: EvidenceBundle) -> RuleResult:
    reported = evidence.interface_samples
    sufficiency = evidence.sufficiency(len(reported), "per-interface network counter")
    sufficient = sufficiency_check("network_interfaces", sufficiency, evidence)
    if not sufficiency.enough:
        reason = sufficiency.reason
        if not reported:
            reason = (
                "The agent did not report per-interface network counters in this window (it may be "
                "older than this metric, or could not read them). Network health is unknown, not healthy."
            )
        return unknown_result("Network errors unknown", reason, [sufficient], evidence_refs=[window_ref(evidence)])

    totals: dict[str, InterfaceTotals] = {}
    for sample in reported:
        for interface in sample.interfaces:
            entry = totals.setdefault(interface.name, InterfaceTotals(interface.name))
            entry.add(
                sample.snapshot_id,
                _total(interface.errors_in, interface.errors_out),
                _total(interface.drops_in, interface.drops_out),
            )

    if not totals:
        return unknown_result(
            "Network errors unknown",
            "The agent reported no network interfaces to check (only loopback or container links were present).",
            [sufficient], evidence_refs=[window_ref(evidence)],
        )

    frequent = evidence.limits.network_frequent_fraction
    statuses = {name: _interface_status(entry, frequent) for name, entry in totals.items()}
    status = worst(statuses.values())
    order = sorted(totals, key=lambda name: (STATUS_ORDER.index(statuses[name]), name))

    observations: list[Observation] = []
    evidence_refs: list[EvidenceRef] = []
    reasoning = [sufficient]
    for name in order:
        entry = totals[name]
        observations += [
            Observation(key=f"interface.{name}.errors_total", metric="network_interfaces", label=f"{name}: errors (in + out)", value=entry.errors, unit="packets", aggregation="total"),
            Observation(key=f"interface.{name}.drops_total", metric="network_interfaces", label=f"{name}: drops (in + out)", value=entry.drops, unit="packets", aggregation="total"),
            Observation(key=f"interface.{name}.error_interval_share", metric="network_interfaces", label=f"{name}: share of intervals with errors", value=None if not entry.intervals else round(entry.share(entry.intervals_with_errors), 3), unit="fraction", aggregation="fraction"),
            Observation(key=f"interface.{name}.drop_interval_share", metric="network_interfaces", label=f"{name}: share of intervals with drops", value=None if not entry.intervals else round(entry.share(entry.intervals_with_drops), 3), unit="fraction", aggregation="fraction"),
            Observation(key=f"interface.{name}.intervals", metric="network_interfaces", label=f"{name}: intervals measured", value=entry.intervals, unit="intervals", aggregation="count"),
        ]
        reasoning += [
            value_check(f"interface.{name}.errors", f"{name}: no errors", "network_interfaces", entry.errors if entry.intervals else None, "==", 0),
            value_check(
                f"interface.{name}.drops_frequent", f"{name}: drops in fewer than {frequent:.0%} of intervals",
                "network_interfaces", entry.share(entry.intervals_with_drops), "<", frequent,
            ),
        ]
        evidence_refs.append(EvidenceRef(kind="interface", name=name, value=entry.errors + entry.drops, note=f"status {statuses[name]}"))
        for snapshot_id, what in ((entry.first_error_snapshot, "first errors"), (entry.first_drop_snapshot, "first drops")):
            if snapshot_id is not None:
                evidence_refs.append(EvidenceRef(kind="snapshot", metric="network_interfaces", snapshot_id=snapshot_id, name=name, note=what))
    evidence_refs.append(window_ref(evidence))

    names = ", ".join(order)
    worst_name = order[0]
    entry = totals[worst_name]
    counts = (
        f"{worst_name} had {fmt(entry.errors)} errors and {fmt(entry.drops)} drops over {fmt(entry.intervals)} intervals "
        f"(errors in {pct(entry.share(entry.intervals_with_errors))}, drops in {pct(entry.share(entry.intervals_with_drops))} of them)"
    )
    if status == "critical":
        title = f"Frequent network errors on {worst_name}"
        summary = f"{counts}. Errors this frequent usually mean a hardware, cable, driver or duplex problem."
    elif status == "warning" and entry.errors:
        title = f"Network errors on {worst_name}"
        summary = f"{counts}. Even occasional errors are worth checking: they usually mean damaged or malformed frames."
    elif status == "warning":
        title = f"Frequent packet drops on {worst_name}"
        summary = f"{counts}. Frequent drops usually mean a full receive or transmit buffer: the interface or host is overloaded."
    elif status == "info":
        title = f"Occasional packet drops on {worst_name}"
        summary = f"{counts}. A few drops are common under bursts of traffic and not a problem by themselves."
    elif status == "ok":
        title = "No network errors or drops"
        summary = f"No errors or drops on {names} during the window."
    else:
        title = "Network errors unknown"
        summary = f"Interfaces {names} were reported, but no complete sample interval was measured yet."
    return RuleResult(status=status, title=title, summary=summary, observations=observations, reasoning=reasoning, evidence_refs=evidence_refs)


RULES = (RuleSpec("network.errors_drops", 1, "network", "network-errors", errors_drops),)
