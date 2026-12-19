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
        # Not rounded: rounding to 0.01 GiB turns up to ~5 MiB of real swap use into 0, which
        # reads as "swap unused". The backend stores double precision, so nothing is lost.
        "swap_used_gb": swap.used / 1024**3,
        # Computed from bytes because psutil rounds swap percent to 0.1 (0.023% would be 0.0).
        "swap_usage_percent": clamp_percent(swap.used / swap.total * 100) if swap.total > 0 else None,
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


# --- Disk: I/O and inodes ----------------------------------------------------

DISK_IO_UNAVAILABLE = {
    "device": None,
    "read_bytes": None,
    "write_bytes": None,
    "read_count": None,
    "write_count": None,
}
INODES_UNAVAILABLE = {"inodes_total": None, "inodes_used": None, "inodes_usage_percent": None}

SYS_DEV_BLOCK = "/sys/dev/block"


def resolve_block_device(path: str, io_keys, sys_dev_block: str = SYS_DEV_BLOCK) -> str | None:
    """Kernel name of the block device holding `path`, as used by disk_io_counters(perdisk=True).

    psutil's per-disk keys are the names in /proc/diskstats ("sda1", "nvme0n1p2", "dm-0"),
    so a name is only returned if it is one of `io_keys`; anything else gives None.

    1. stat(path) gives the device number; /sys/dev/block/MAJOR:MINOR links to the kernel
       name. This works even when the mount table shows an alias such as /dev/root.
    2. Otherwise, the device in the mount table, with symlinks resolved
       (/dev/mapper/vg-root -> /dev/dm-0, /dev/disk/by-uuid/... -> /dev/sda1).

    Filesystems without a real block device (overlay, tmpfs, 9p, btrfs subvolumes with an
    anonymous device number) match nothing and give None.
    """
    st_dev = os.stat(path).st_dev
    sys_link = os.path.join(sys_dev_block, f"{os.major(st_dev)}:{os.minor(st_dev)}")
    if os.path.exists(sys_link):
        name = os.path.basename(os.path.realpath(sys_link))
        if name in io_keys:
            return name

    for partition in psutil.disk_partitions(all=False):
        if partition.mountpoint == path:
            name = os.path.basename(os.path.realpath(partition.device))
            if name in io_keys:
                return name
    return None


def read_disk_io_counters(path: str = "/") -> dict:
    """Cumulative read/write bytes and operations of the block device holding `path`.

    Only that device is measured: psutil's all-disk total also counts ram*, loop* and
    stacked devices (a dm-0 on top of sda2 would be counted twice), which would mislead.
    """
    per_disk = psutil.disk_io_counters(perdisk=True)
    if not per_disk:
        return dict(DISK_IO_UNAVAILABLE)
    device = resolve_block_device(path, per_disk.keys())
    if device is None:
        return dict(DISK_IO_UNAVAILABLE)
    io = per_disk[device]
    return {
        "device": device,
        "read_bytes": io.read_bytes,
        "write_bytes": io.write_bytes,
        "read_count": io.read_count,
        "write_count": io.write_count,
    }


def get_inode_usage(path: str = "/") -> dict[str, int | float | None]:
    """Inodes (one per file or directory) on the filesystem holding `path`, like `df -i`.

    A filesystem can run out of inodes while it still has free space. Some filesystems
    (btrfs, many FUSE and network filesystems) report 0 inodes: that is "not reported",
    so None, not 0 %.
    """
    stats = os.statvfs(path)
    total = stats.f_files
    if total <= 0:
        return dict(INODES_UNAVAILABLE)
    used = max(0, total - stats.f_ffree)
    return {
        "inodes_total": total,
        "inodes_used": used,
        "inodes_usage_percent": round(clamp_percent(used / total * 100), 2),
    }


# --- Network: per-interface errors and drops ----------------------------------

INTERFACES_UNAVAILABLE = {"interfaces": None}

# The backend accepts up to 32; the agent sends at most 16 to keep each snapshot small.
MAX_INTERFACES = 16

# Loopback never has meaningful errors. veth* are the host ends of container links; their
# problems also show on the bridge they belong to, and a busy Docker host has dozens.
SKIPPED_INTERFACE_PREFIXES = ("veth",)
SKIPPED_INTERFACES = {"lo"}

# Software bridges and overlays: kept, but listed after physical-looking interfaces so the
# cap never pushes out eth0 / ens3 / wlan0 on a host with many bridges.
VIRTUAL_INTERFACE_PREFIXES = ("br-", "docker", "virbr", "cni", "flannel", "cali", "vxlan")


def select_interfaces(names) -> list[str]:
    """Interfaces worth reporting, physical-looking ones first, at most MAX_INTERFACES."""
    candidates = [
        name
        for name in names
        if name not in SKIPPED_INTERFACES and not name.startswith(SKIPPED_INTERFACE_PREFIXES)
    ]
    candidates.sort(key=lambda name: (name.startswith(VIRTUAL_INTERFACE_PREFIXES), name))
    return candidates[:MAX_INTERFACES]


def read_interface_counters() -> dict[str, dict[str, dict[str, int]]]:
    """Cumulative error and drop counters per selected interface, since boot."""
    per_nic = psutil.net_io_counters(pernic=True)
    return {
        "interfaces": {
            name: {
                "errin": per_nic[name].errin,
                "errout": per_nic[name].errout,
                "dropin": per_nic[name].dropin,
                "dropout": per_nic[name].dropout,
            }
            for name in select_interfaces(per_nic)
        }
    }


def interface_error_deltas(current: dict | None, previous: dict | None) -> list[dict] | None:
    """Errors and drops per interface since the previous snapshot.

    None if the counters are unavailable. On the first snapshot, or for an interface that
    just appeared, the interface is listed with None counts: present, but no interval yet.
    """
    if current is None:
        return None
    previous = previous or {}
    deltas = []
    for name, now in current.items():
        before = previous.get(name, {})
        deltas.append(
            {
                "name": name,
                "errors_in": counter_delta(now["errin"], before.get("errin")),
                "errors_out": counter_delta(now["errout"], before.get("errout")),
                "drops_in": counter_delta(now["dropin"], before.get("dropin")),
                "drops_out": counter_delta(now["dropout"], before.get("dropout")),
            }
        )
    return deltas
