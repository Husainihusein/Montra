"""Builders for investigation tests: Samples and EvidenceBundles without a database.

Samples are 6 seconds apart (the agent's expected interval) starting at WINDOW_START, so a
15-minute window [WINDOW_START, WINDOW_START + 15 min) holds 150 samples, the expected count.
Every metric defaults to a calm, healthy value; tests override only what they examine.
"""

from datetime import datetime, timedelta, timezone

from app.investigations.evidence import EvidenceBundle, InterfaceSample, Sample
from app.thresholds import INVESTIGATION_LIMITS

WINDOW_START = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
INTERVAL = timedelta(seconds=6)

HEALTHY = dict(
    logical_cores=8,
    cpu_usage_percent=10.0,
    memory_total_gb=16.0,
    memory_available_gb=12.0,
    memory_usage_percent=25.0,
    disk_path="/",
    disk_total_gb=100.0,
    disk_used_gb=40.0,
    disk_free_gb=60.0,
    disk_usage_percent=40.0,
    load_1=0.8,
    load_5=0.7,
    load_15=0.6,
    cpu_user_percent=6.0,
    cpu_system_percent=3.0,
    cpu_iowait_percent=0.5,
    cpu_steal_percent=0.0,
    swap_total_gb=2.0,
    swap_used_gb=0.0,
    swap_usage_percent=0.0,
    swap_in_mb_s=0.0,
    swap_out_mb_s=0.0,
    disk_device="sdd",
    disk_read_mb_s=0.5,
    disk_write_mb_s=0.5,
    disk_read_iops=5.0,
    disk_write_iops=5.0,
    disk_inodes_total=1_000_000,
    disk_inodes_used=100_000,
    disk_inodes_usage_percent=10.0,
)

# What an agent from before Phase 1 sends: none of the investigation metrics.
PHASE_1_FIELDS = (
    "load_1", "load_5", "load_15", "cpu_user_percent", "cpu_system_percent",
    "cpu_iowait_percent", "cpu_steal_percent", "swap_total_gb", "swap_used_gb",
    "swap_usage_percent", "swap_in_mb_s", "swap_out_mb_s", "disk_device", "disk_read_mb_s",
    "disk_write_mb_s", "disk_read_iops", "disk_write_iops", "disk_inodes_total",
    "disk_inodes_used", "disk_inodes_usage_percent",
)


def healthy_interfaces() -> tuple[InterfaceSample, ...]:
    return (InterfaceSample("eth0", 0, 0, 0, 0),)


def make_sample(index: int, *, old_agent: bool = False, **overrides) -> Sample:
    """The sample `index` intervals after WINDOW_START. Overrides may be values or
    callables taking the index (for ramps and patterns)."""
    values = dict(HEALTHY)
    values["snapshot_id"] = index + 1
    values["timestamp"] = WINDOW_START + index * INTERVAL
    values["interfaces"] = healthy_interfaces()
    if old_agent:
        values.update(dict.fromkeys(PHASE_1_FIELDS))
        values["interfaces"] = None
    for name, value in overrides.items():
        values[name] = value(index) if callable(value) else value
    return Sample(**values)


def make_samples(count: int = 150, start: int = 0, **overrides) -> list[Sample]:
    return [make_sample(index, **overrides) for index in range(start, start + count)]


def make_evidence(samples, minutes: int = 15, limits=INVESTIGATION_LIMITS) -> EvidenceBundle:
    return EvidenceBundle(
        hostname="montra-dev",
        window_start=WINDOW_START,
        window_end=WINDOW_START + timedelta(minutes=minutes),
        samples=tuple(samples),
        limits=limits,
    )
