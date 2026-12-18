"""Montra agent: collect this Linux machine's resources every few seconds, print them
and send them to the Montra backend."""

import platform
import socket
import time
from datetime import datetime, timezone

import psutil

from api_client import send_snapshot

# Seconds to wait between snapshots. Change this to collect more or less often.
COLLECTION_INTERVAL = 5


def bytes_to_gb(num_bytes: int) -> float:
    """Convert bytes to gigabytes (GiB, base 1024), rounded to 2 decimals."""
    return round(num_bytes / (1024**3), 2)


def get_system_info() -> dict[str, str]:
    return {
        "hostname": socket.gethostname(),
        # e.g. "Linux 6.8.0-45-generic"
        "os": f"{platform.system()} {platform.release()}",
    }


def get_cpu_info() -> dict[str, float | int | None]:
    return {
        # Measures CPU usage over 1 second, so this call takes ~1 second.
        "usage_percent": psutil.cpu_percent(interval=1),
        "logical_cores": psutil.cpu_count(logical=True),
        # Can be None on some systems (e.g. certain VMs).
        "physical_cores": psutil.cpu_count(logical=False),
    }


def get_memory_info() -> dict[str, float]:
    memory = psutil.virtual_memory()
    return {
        "total_gb": bytes_to_gb(memory.total),
        "used_gb": bytes_to_gb(memory.used),
        "available_gb": bytes_to_gb(memory.available),
        "usage_percent": memory.percent,
    }


def get_disk_info(path: str = "/") -> dict[str, float | str]:
    disk = psutil.disk_usage(path)
    return {
        "path": path,
        "total_gb": bytes_to_gb(disk.total),
        "used_gb": bytes_to_gb(disk.used),
        "free_gb": bytes_to_gb(disk.free),
        "usage_percent": disk.percent,
    }


def get_network_info() -> dict[str, int]:
    # Counters are totals since boot, summed across all network interfaces.
    network = psutil.net_io_counters()
    return {
        "bytes_sent": network.bytes_sent,
        "bytes_received": network.bytes_recv,
    }


def calculate_throughput_mb_s(
    current_bytes: int, previous_bytes: int, elapsed_seconds: float
) -> float | None:
    """Return throughput in MB/s (1 MB = 1,000,000 bytes), or None if it can't be calculated."""
    if elapsed_seconds <= 0:
        return None

    bytes_transferred = current_bytes - previous_bytes
    # A negative difference means the counter was reset (e.g. an interface restarted).
    if bytes_transferred < 0:
        return None

    return bytes_transferred / elapsed_seconds / 1_000_000


def format_throughput(throughput_mb_s: float | None) -> str:
    if throughput_mb_s is None:
        return "N/A"
    # Show small values in KB/s (1 MB = 1000 KB) so low activity doesn't appear as 0.00 MB/s.
    if throughput_mb_s < 1:
        return f"{throughput_mb_s * 1000:.2f} KB/s"
    return f"{throughput_mb_s:.2f} MB/s"


def collect_snapshot(
    previous_network: dict[str, int] | None, previous_time: float | None
) -> dict:
    """Collect all metrics into one dictionary. Nothing is printed here."""
    system = get_system_info()
    cpu = get_cpu_info()
    memory = get_memory_info()
    disk = get_disk_info("/")
    network = get_network_info()
    # Record the time right after reading the network counters so they match.
    current_time = time.monotonic()
    # UTC in ISO 8601 with its offset, e.g. "2026-12-18T03:37:04+00:00", so the backend
    # knows exactly which moment this is, whatever timezone the machine is set to.
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")

    # First snapshot: there is no earlier reading to compare against yet.
    elapsed_seconds = None
    upload_mb_s = None
    download_mb_s = None

    if previous_network is not None and previous_time is not None:
        elapsed_seconds = current_time - previous_time
        upload_mb_s = calculate_throughput_mb_s(
            network["bytes_sent"], previous_network["bytes_sent"], elapsed_seconds
        )
        download_mb_s = calculate_throughput_mb_s(
            network["bytes_received"], previous_network["bytes_received"], elapsed_seconds
        )

    return {
        "timestamp": timestamp,
        # Monotonic clock value, used only to measure time between snapshots.
        "monotonic_time": current_time,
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

    print("\n[Memory]")
    print(f"  Total:            {memory['total_gb']} GB")
    print(f"  Used:             {memory['used_gb']} GB")
    print(f"  Available:        {memory['available_gb']} GB")
    print(f"  Usage:            {memory['usage_percent']}%")

    print(f"\n[Disk ({disk['path']})]")
    print(f"  Total:            {disk['total_gb']} GB")
    print(f"  Used:             {disk['used_gb']} GB")
    print(f"  Free:             {disk['free_gb']} GB")
    print(f"  Usage:            {disk['usage_percent']}%")

    print("\n[Network]")
    print(f"  Bytes sent:       {network['bytes_sent']:,}")
    print(f"  Bytes received:   {network['bytes_received']:,}")
    print(f"  Upload:           {upload_text}")
    print(f"  Download:         {download_text}")


def run_monitoring_loop() -> None:
    print(f"Montra agent started. Collecting every {COLLECTION_INTERVAL} seconds.")
    print("Press Ctrl+C to stop.")

    # The previous snapshot's network reading and time; empty until the first snapshot.
    previous_network: dict[str, int] | None = None
    previous_time: float | None = None

    try:
        while True:
            snapshot = collect_snapshot(previous_network, previous_time)
            print_report(snapshot)
            # A failed send is reported but does not stop the agent.
            send_snapshot(snapshot)

            # Remember this snapshot's readings for the next throughput calculation.
            previous_network = snapshot["network"]
            previous_time = snapshot["monotonic_time"]

            time.sleep(COLLECTION_INTERVAL)
    except KeyboardInterrupt:
        # Ctrl+C raises KeyboardInterrupt; catching it avoids printing a traceback.
        print("\nMontra agent stopped. Goodbye!")


if __name__ == "__main__":
    run_monitoring_loop()
