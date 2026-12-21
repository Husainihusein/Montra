"""Montra agent: collect this Linux machine's resources every few seconds, print them
and send them to the Montra backend."""

import platform
import socket
import time
from datetime import datetime, timezone

import psutil

from api_client import METRICS_URL, send_snapshot
from linux_metrics import (
    DISK_IO_UNAVAILABLE,
    INODES_UNAVAILABLE,
    INTERFACES_UNAVAILABLE,
    LOAD_UNAVAILABLE,
    SWAP_COUNTERS_UNAVAILABLE,
    SWAP_UNAVAILABLE,
    bytes_to_gb,
    cpu_time_breakdown,
    get_inode_usage,
    get_load_average,
    get_swap_usage,
    interface_error_deltas,
    rate_per_second,
    read_disk_io_counters,
    read_interface_counters,
    read_swap_counters,
    safe_collect,
    usage_from_times_percent,
)

# Seconds to wait between snapshots. Change this to collect more or less often.
COLLECTION_INTERVAL = 5


def get_system_info() -> dict[str, str]:
    return {
        "hostname": socket.gethostname(),
        # e.g. "Linux 6.8.0-45-generic"
        "os": f"{platform.system()} {platform.release()}",
    }


def get_cpu_info() -> dict[str, float | int | None]:
    # Measures CPU time over 1 second, so this call takes ~1 second. One measurement gives
    # both overall usage and the breakdown, so the agent still waits only once per snapshot.
    times = psutil.cpu_times_percent(interval=1)
    return {
        "usage_percent": usage_from_times_percent(times),
        "logical_cores": psutil.cpu_count(logical=True),
        # Can be None on some systems (e.g. certain VMs).
        "physical_cores": psutil.cpu_count(logical=False),
        **cpu_time_breakdown(times),
        **safe_collect("Load average", get_load_average, LOAD_UNAVAILABLE),
    }


def get_memory_info() -> dict[str, float]:
    memory = psutil.virtual_memory()
    return {
        "total_gb": bytes_to_gb(memory.total),
        "used_gb": bytes_to_gb(memory.used),
        "available_gb": bytes_to_gb(memory.available),
        "usage_percent": memory.percent,
        **safe_collect("Swap usage", get_swap_usage, SWAP_UNAVAILABLE),
    }


def get_disk_info(path: str = "/") -> dict[str, float | str]:
    disk = psutil.disk_usage(path)
    return {
        "path": path,
        "total_gb": bytes_to_gb(disk.total),
        "used_gb": bytes_to_gb(disk.used),
        "free_gb": bytes_to_gb(disk.free),
        "usage_percent": disk.percent,
        **safe_collect("Inode usage", lambda: get_inode_usage(path), INODES_UNAVAILABLE),
    }


def get_network_info() -> dict[str, int]:
    # Counters are totals since boot, summed across all network interfaces.
    network = psutil.net_io_counters()
    return {
        "bytes_sent": network.bytes_sent,
        "bytes_received": network.bytes_recv,
    }


def calculate_throughput_mb_s(
    current_bytes: int | None, previous_bytes: int | None, elapsed_seconds: float | None
) -> float | None:
    """Return throughput in MB/s (1 MB = 1,000,000 bytes), or None if it can't be calculated.

    None on the first snapshot, when no time has passed, or when the counter was reset
    (a negative difference, e.g. an interface restarted).
    """
    bytes_per_second = rate_per_second(current_bytes, previous_bytes, elapsed_seconds)
    if bytes_per_second is None:
        return None
    return bytes_per_second / 1_000_000


def format_throughput(throughput_mb_s: float | None) -> str:
    if throughput_mb_s is None:
        return "N/A"
    # Show small values in KB/s (1 MB = 1000 KB) so low activity doesn't appear as 0.00 MB/s.
    if throughput_mb_s < 1:
        return f"{throughput_mb_s * 1000:.2f} KB/s"
    return f"{throughput_mb_s:.2f} MB/s"


def format_optional(value: float | int | None, unit: str = "") -> str:
    """Show a metric that may be unavailable: "N/A" for None (or a missing key, read with
    .get()), never a misleading 0."""
    if value is None:
        return "N/A"
    return f"{value}{unit}"


def format_small_gb(value_gb: float | None) -> str:
    """A size that can be tiny (e.g. swap in use): GB above 0.01 GB, otherwise MB or KB, so a
    small non-zero amount never prints as 0.0 GB. Binary units, like the rest of the report."""
    if value_gb is None:
        return "N/A"
    if value_gb == 0 or value_gb >= 0.01:
        return f"{value_gb:.2f} GB"
    if value_gb * 1024 >= 0.01:
        return f"{value_gb * 1024:.2f} MB"
    return f"{value_gb * 1024 * 1024:.0f} KB"


def format_small_percent(percent: float | None) -> str:
    """A percentage that can be tiny: two significant figures below 0.1%, never "0.0%"."""
    if percent is None:
        return "N/A"
    if percent == 0 or percent >= 0.1:
        return f"{percent:.1f}%"
    return f"{percent:.2g}%"


def format_iops(iops: float | None) -> str:
    return "N/A" if iops is None else f"{iops:.1f}"


def collect_snapshot(previous_snapshot: dict | None = None) -> dict:
    """Collect all metrics into one dictionary. Nothing is printed here.

    Rates (throughput and the like) compare this snapshot's cumulative counters with
    `previous_snapshot`'s, so pass the snapshot returned last time (None the first time).
    """
    system = get_system_info()
    cpu = get_cpu_info()
    memory = get_memory_info()
    disk = get_disk_info("/")
    network = get_network_info()
    interface_counters = safe_collect(
        "Network interface errors", read_interface_counters, INTERFACES_UNAVAILABLE
    )["interfaces"]
    swap_counters = safe_collect("Swap activity", read_swap_counters, SWAP_COUNTERS_UNAVAILABLE)
    disk_io = safe_collect(
        "Disk I/O", lambda: read_disk_io_counters(disk["path"]), DISK_IO_UNAVAILABLE
    )
    # Record the time right after reading the cumulative counters so they match.
    current_time = time.monotonic()
    # UTC in ISO 8601 with its offset, e.g. "2026-12-18T03:37:04+00:00", so the backend
    # knows exactly which moment this is, whatever timezone the machine is set to.
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")

    # Raw cumulative counters, kept for the next snapshot's rate calculations.
    # Internal only: api_client.build_payload() removes them before sending.
    counters = {
        "network": network,
        "swap": swap_counters,
        "disk_io": disk_io,
        "interfaces": interface_counters,
    }

    # First snapshot: there is no earlier reading to compare against yet, so every rate is None.
    previous_counters: dict = {}
    elapsed_seconds = None
    if previous_snapshot is not None:
        previous_counters = previous_snapshot["counters"]
        elapsed_seconds = current_time - previous_snapshot["monotonic_time"]

    previous_network = previous_counters.get("network", {})
    upload_mb_s = calculate_throughput_mb_s(
        network["bytes_sent"], previous_network.get("bytes_sent"), elapsed_seconds
    )
    download_mb_s = calculate_throughput_mb_s(
        network["bytes_received"], previous_network.get("bytes_received"), elapsed_seconds
    )

    previous_swap = previous_counters.get("swap", {})
    memory["swap_in_mb_s"] = calculate_throughput_mb_s(
        swap_counters["swap_in_bytes"], previous_swap.get("swap_in_bytes"), elapsed_seconds
    )
    memory["swap_out_mb_s"] = calculate_throughput_mb_s(
        swap_counters["swap_out_bytes"], previous_swap.get("swap_out_bytes"), elapsed_seconds
    )

    previous_io = previous_counters.get("disk_io", {})
    if previous_io.get("device") != disk_io["device"]:
        # A different device (or none) last time: its counters can't be compared with these.
        previous_io = {}
    disk["device"] = disk_io["device"]
    disk["read_mb_s"] = calculate_throughput_mb_s(
        disk_io["read_bytes"], previous_io.get("read_bytes"), elapsed_seconds
    )
    disk["write_mb_s"] = calculate_throughput_mb_s(
        disk_io["write_bytes"], previous_io.get("write_bytes"), elapsed_seconds
    )
    disk["read_iops"] = rate_per_second(
        disk_io["read_count"], previous_io.get("read_count"), elapsed_seconds
    )
    disk["write_iops"] = rate_per_second(
        disk_io["write_count"], previous_io.get("write_count"), elapsed_seconds
    )

    return {
        "timestamp": timestamp,
        # Monotonic clock value, used only to measure time between snapshots.
        "monotonic_time": current_time,
        "counters": counters,
        "system": system,
        "cpu": cpu,
        "memory": memory,
        "disk": disk,
        "network": {
            "bytes_sent": network["bytes_sent"],
            "bytes_received": network["bytes_received"],
            # None on the first snapshot, or if throughput couldn't be calculated.
            "elapsed_seconds": elapsed_seconds,
            "upload_mb_s": upload_mb_s,
            "download_mb_s": download_mb_s,
            # Errors/drops per interface during this sample; None if unavailable.
            "interfaces": interface_error_deltas(
                interface_counters, previous_counters.get("interfaces")
            ),
        },
    }


def print_report(snapshot: dict) -> None:
    """Display a snapshot from collect_snapshot() in the terminal."""
    system = snapshot["system"]
    cpu = snapshot["cpu"]
    memory = snapshot["memory"]
    disk = snapshot["disk"]
    network = snapshot["network"]

    if network["elapsed_seconds"] is None:
        # First snapshot: no previous reading yet.
        upload_text = "Calculating..."
        download_text = "Calculating..."
    else:
        upload_text = format_throughput(network["upload_mb_s"])
        download_text = format_throughput(network["download_mb_s"])

    # Show the UTC timestamp in this machine's local time, as the report did before.
    local_time = datetime.fromisoformat(snapshot["timestamp"]).astimezone()
    print(f"\n=== Montra System Snapshot ({local_time:%Y-%m-%d %H:%M:%S}) ===")

    print("\n[System]")
    print(f"  Hostname:         {system['hostname']}")
    print(f"  Operating system: {system['os']}")

    print("\n[CPU]")
    print(f"  Usage:            {cpu['usage_percent']}%")
    print(f"  Logical cores:    {cpu['logical_cores']}")
    print(f"  Physical cores:   {cpu['physical_cores']}")
    print(
        f"  Load (1/5/15 m):  {format_optional(cpu.get('load_1'))} / "
        f"{format_optional(cpu.get('load_5'))} / {format_optional(cpu.get('load_15'))}"
    )
    print(
        f"  Time split:       user {format_optional(cpu.get('user_percent'), '%')}, "
        f"system {format_optional(cpu.get('system_percent'), '%')}, "
        f"iowait {format_optional(cpu.get('iowait_percent'), '%')}, "
        f"steal {format_optional(cpu.get('steal_percent'), '%')}"
    )

    print("\n[Memory]")
    print(f"  Total:            {memory['total_gb']} GB")
    print(f"  Used:             {memory['used_gb']} GB")
    print(f"  Available:        {memory['available_gb']} GB")
    print(f"  Usage:            {memory['usage_percent']}%")
    print(
        f"  Swap:             {format_small_gb(memory.get('swap_used_gb'))} of "
        f"{format_optional(memory.get('swap_total_gb'), ' GB')} "
        f"({format_small_percent(memory.get('swap_usage_percent'))})"
    )
    print(
        f"  Swap in / out:    {format_throughput(memory.get('swap_in_mb_s'))} / "
        f"{format_throughput(memory.get('swap_out_mb_s'))}"
    )

    print(f"\n[Disk ({disk['path']})]")
    print(f"  Total:            {disk['total_gb']} GB")
    print(f"  Used:             {disk['used_gb']} GB")
    print(f"  Free:             {disk['free_gb']} GB")
    print(f"  Usage:            {disk['usage_percent']}%")
    print(
        f"  Inodes:           {format_optional(disk.get('inodes_used'))} of "
        f"{format_optional(disk.get('inodes_total'))} "
        f"({format_optional(disk.get('inodes_usage_percent'), '%')})"
    )
    print(f"  Device:           {format_optional(disk.get('device'))}")
    print(
        f"  Read / write:     {format_throughput(disk.get('read_mb_s'))} / "
        f"{format_throughput(disk.get('write_mb_s'))}"
    )
    print(
        f"  IOPS (r / w):     {format_iops(disk.get('read_iops'))} / "
        f"{format_iops(disk.get('write_iops'))}"
    )

    print("\n[Network]")
    print(f"  Bytes sent:       {network['bytes_sent']:,}")
    print(f"  Bytes received:   {network['bytes_received']:,}")
    print(f"  Upload:           {upload_text}")
    print(f"  Download:         {download_text}")
    interfaces = network.get("interfaces")
    if interfaces is None:
        print("  Interfaces:       N/A")
    for interface in interfaces or []:
        print(
            f"  {interface['name'] + ':':<17} "
            f"errors in/out {format_optional(interface['errors_in'])}/"
            f"{format_optional(interface['errors_out'])}, "
            f"drops in/out {format_optional(interface['drops_in'])}/"
            f"{format_optional(interface['drops_out'])}"
        )


def run_monitoring_loop() -> None:
    print(f"Montra agent started. Collecting every {COLLECTION_INTERVAL} seconds.")
    print(f"Sending snapshots to {METRICS_URL}")
    print("Press Ctrl+C to stop.")

    # The previous snapshot, whose counters the next one's rates are calculated from.
    previous_snapshot: dict | None = None

    try:
        while True:
            snapshot = collect_snapshot(previous_snapshot)
            print_report(snapshot)
            # A failed send is reported but does not stop the agent.
            send_snapshot(snapshot)

            previous_snapshot = snapshot

            time.sleep(COLLECTION_INTERVAL)
    except KeyboardInterrupt:
        # Ctrl+C raises KeyboardInterrupt; catching it avoids printing a traceback.
        print("\nMontra agent stopped. Goodbye!")


if __name__ == "__main__":
    run_monitoring_loop()
