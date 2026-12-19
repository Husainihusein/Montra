"""Montra agent: Linux metrics that give the investigation engine its evidence.

Every value here may be unavailable: a kernel without a counter, a filesystem without
inodes, a container without a block device, WSL quirks. Unavailable always means None,
never 0, so the backend can tell "not measured" apart from "measured as zero".

Rates (MB/s, IOPS, errors per sample) are computed here, from the change in a cumulative
counter between two snapshots, exactly as the agent already does for network throughput.
"""

import os
import warnings

import psutil

# Problems a collector may hit on an unusual system. Anything else is a real bug and is
# allowed to surface.
COLLECTION_ERRORS = (OSError, psutil.Error, AttributeError, NotImplementedError, KeyError, ValueError)

# Names of collectors that have already printed a warning, so a metric that is permanently
# unavailable (e.g. on WSL) is reported once instead of every few seconds.
_warned: set[str] = set()


def bytes_to_gb(num_bytes: int) -> float:
    """Convert bytes to gigabytes (GiB, base 1024), rounded to 2 decimals."""
    return round(num_bytes / (1024**3), 2)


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


# --- CPU ---------------------------------------------------------------------

# CPU time kinds the investigation rules use: user (applications), system (kernel),
# iowait (idle while waiting for disk) and steal (taken by the hypervisor for other guests).
CPU_TIME_FIELDS = ("user", "system", "iowait", "steal")

LOAD_UNAVAILABLE = {"load_1": None, "load_5": None, "load_15": None}


def clamp_percent(value: float | None) -> float | None:
    """Keep a percentage within 0-100 (rounding can nudge it just outside); None stays None."""
    if value is None:
        return None
    return min(100.0, max(0.0, value))


def usage_from_times_percent(times) -> float:
    """Overall CPU usage from a psutil.cpu_times_percent() result.

    Busy time is everything except idle and iowait (iowait is idle time spent waiting for
    disk). This is the formula psutil.cpu_percent() uses on Linux, so usage_percent keeps its
    meaning; the inputs are rounded to 0.1, so the result can differ from it by about 0.1.
    """
    if sum(times) == 0:
        # No CPU time passed between the two readings; psutil.cpu_percent() reports 0 then.
        return 0.0
    idle = times.idle + getattr(times, "iowait", 0.0)
    return round(clamp_percent(100.0 - idle), 1)


def cpu_time_breakdown(times) -> dict[str, float | None]:
    """user/system/iowait/steal percentages; a kind this platform doesn't report is None."""
    return {f"{field}_percent": clamp_percent(getattr(times, field, None)) for field in CPU_TIME_FIELDS}


def get_load_average() -> dict[str, float]:
    """Load average over 1, 5 and 15 minutes, from /proc/loadavg.

    On Linux this counts tasks running or waiting to run *and* tasks in uninterruptible
    sleep (usually waiting for disk), so high load with low CPU usage points to I/O.
    """
    load_1, load_5, load_15 = os.getloadavg()  # OSError if the system can't provide it
    return {"load_1": round(load_1, 2), "load_5": round(load_5, 2), "load_15": round(load_15, 2)}


# --- Memory: swap ------------------------------------------------------------

SWAP_UNAVAILABLE = {"swap_total_gb": None, "swap_used_gb": None, "swap_usage_percent": None}
SWAP_COUNTERS_UNAVAILABLE = {"swap_in_bytes": None, "swap_out_bytes": None}

VMSTAT_PATH = "/proc/vmstat"


def get_swap_usage() -> dict[str, float | None]:
    """How much swap exists and is in use. swap_total_gb == 0 means no swap is configured,
    and then the usage percentage is None: 0 of 0 has no meaningful percentage."""
    with warnings.catch_warnings():
        # psutil warns when it can't read swap activity from /proc/vmstat; this function
        # doesn't use those fields (read_swap_counters() does, without psutil's 0 fallback).
        warnings.simplefilter("ignore", RuntimeWarning)
        swap = psutil.swap_memory()
    return {
        "swap_total_gb": bytes_to_gb(swap.total),
        "swap_used_gb": bytes_to_gb(swap.used),
        "swap_usage_percent": clamp_percent(swap.percent) if swap.total > 0 else None,
    }


def read_swap_counters(vmstat_path: str = VMSTAT_PATH) -> dict[str, int | None]:
    """Bytes swapped in and out since boot, from the kernel's pswpin/pswpout page counters.

    Read directly instead of psutil.swap_memory().sin/sout because psutil reports 0 when the
    counters are missing (unknown would look like "no swapping") and assumes 4 KiB pages.
    """
    page_size = os.sysconf("SC_PAGE_SIZE")
    pages: dict[str, int] = {}
    with open(vmstat_path, encoding="ascii") as vmstat:
        for line in vmstat:
            name, _, value = line.partition(" ")
            if name in ("pswpin", "pswpout"):
                pages[name] = int(value)
    return {
        "swap_in_bytes": pages["pswpin"] * page_size if "pswpin" in pages else None,
        "swap_out_bytes": pages["pswpout"] * page_size if "pswpout" in pages else None,
    }
