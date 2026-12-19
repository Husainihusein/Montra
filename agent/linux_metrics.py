"""Montra agent: Linux metrics that give the investigation engine its evidence.

Every value here may be unavailable: a kernel without a counter, a filesystem without
inodes, a container without a block device, WSL quirks. Unavailable always means None,
never 0, so the backend can tell "not measured" apart from "measured as zero".

Rates (MB/s, IOPS, errors per sample) are computed here, from the change in a cumulative
counter between two snapshots, exactly as the agent already does for network throughput.
"""

import psutil

# Problems a collector may hit on an unusual system. Anything else is a real bug and is
# allowed to surface.
COLLECTION_ERRORS = (OSError, psutil.Error, AttributeError, NotImplementedError, KeyError, ValueError)

# Names of collectors that have already printed a warning, so a metric that is permanently
# unavailable (e.g. on WSL) is reported once instead of every few seconds.
_warned: set[str] = set()


def rate_per_second(
    current: float | None, previous: float | None, elapsed_seconds: float | None
) -> float | None:
    """Change per second of a cumulative counter, or None if it can't be calculated.

    None when either reading is missing (first snapshot, metric unavailable), when no time
    has passed, or when the counter went backwards (it was reset, e.g. a device was
    re-attached). A reset must not be reported as a huge negative or zero rate.
    """
    if current is None or previous is None or elapsed_seconds is None or elapsed_seconds <= 0:
        return None
    change = current - previous
    if change < 0:
        return None
    return change / elapsed_seconds


def counter_delta(current: int | None, previous: int | None) -> int | None:
    """How much a cumulative counter grew since the previous snapshot, or None if unknown."""
    if current is None or previous is None:
        return None
    change = current - previous
    return change if change >= 0 else None


def safe_collect(name: str, collector, unavailable: dict) -> dict:
    """Run one collector; if the system can't provide the metric, return `unavailable` instead.

    One failing metric must never stop the whole snapshot from being sent.
    """
    try:
        return collector()
    except COLLECTION_ERRORS as error:
        if name not in _warned:
            _warned.add(name)
            print(f"\n[Agent] {name} unavailable on this system ({type(error).__name__}: {error})")
        return dict(unavailable)
