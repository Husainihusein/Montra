"""Metrics module: stores monitoring snapshots sent by Montra agents and serves them back."""

import logging
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Select, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import MetricSnapshotRecord

logger = logging.getLogger(__name__)

HISTORY_DEFAULT_LIMIT = 100  # About 10 minutes of data at the agent's ~6-second interval.
HISTORY_MAX_LIMIT = 1000

router = APIRouter(prefix="/api/v1/metrics", tags=["metrics"])

# Validation for the optional metrics added for investigations. None always means "not
# available" (older agent, unsupported platform, first sample): it is never turned into 0.
Percent = Annotated[float, Field(ge=0, le=100)]
NonNegativeFloat = Annotated[float, Field(ge=0)]
NonNegativeInt = Annotated[int, Field(ge=0)]


class SystemInfo(BaseModel):
    hostname: str
    os: str


class CpuInfo(BaseModel):
    usage_percent: float
    logical_cores: int
    # Some systems (e.g. certain VMs) cannot report physical cores.
    physical_cores: int | None
    # Load average: runnable + uninterruptible (usually I/O-waiting) tasks, over 1/5/15 minutes.
    load_1: NonNegativeFloat | None = None
    load_5: NonNegativeFloat | None = None
    load_15: NonNegativeFloat | None = None
    # Share of CPU time over the sample, by kind. steal is time a hypervisor gave to other guests.
    user_percent: Percent | None = None
    system_percent: Percent | None = None
    iowait_percent: Percent | None = None
    steal_percent: Percent | None = None


class MemoryInfo(BaseModel):
    total_gb: float
    used_gb: float
    available_gb: float
    usage_percent: float
    # swap_total_gb == 0 means no swap is configured.
    swap_total_gb: NonNegativeFloat | None = None
    swap_used_gb: NonNegativeFloat | None = None
    swap_usage_percent: Percent | None = None
    # Pages moved between RAM and swap during the sample (MB/s, 1 MB = 1,000,000 bytes).
    swap_in_mb_s: NonNegativeFloat | None = None
    swap_out_mb_s: NonNegativeFloat | None = None


class DiskInfo(BaseModel):
    path: str
    total_gb: float
    used_gb: float
    free_gb: float
    usage_percent: float
    # Kernel name of the block device holding `path` (e.g. "sda1", "nvme0n1p2", "dm-0").
    device: str | None = Field(default=None, min_length=1, max_length=255)
    read_mb_s: NonNegativeFloat | None = None
    write_mb_s: NonNegativeFloat | None = None
    read_iops: NonNegativeFloat | None = None
    write_iops: NonNegativeFloat | None = None
    # None when the filesystem does not report inodes (e.g. btrfs).
    inodes_total: NonNegativeInt | None = None
    inodes_used: NonNegativeInt | None = None
    inodes_usage_percent: Percent | None = None


class NetworkInterfaceInfo(BaseModel):
    """Errors and dropped packets on one network interface during the sample."""

    name: str = Field(min_length=1, max_length=64)
    # Null on the agent's first snapshot or after a counter reset.
    errors_in: NonNegativeInt | None = None
    errors_out: NonNegativeInt | None = None
    drops_in: NonNegativeInt | None = None
    drops_out: NonNegativeInt | None = None


MAX_INTERFACES = 32


class NetworkInfo(BaseModel):
    bytes_sent: int
    bytes_received: int
    # Null on the agent's first snapshot, or when throughput could not be calculated.
    elapsed_seconds: float | None
    upload_mb_s: float | None
    download_mb_s: float | None
    # Null when the agent does not report interfaces; [] when it found none worth reporting.
    interfaces: list[NetworkInterfaceInfo] | None = Field(default=None, max_length=MAX_INTERFACES)


class MetricSnapshot(BaseModel):
    """One monitoring snapshot from an agent (the agent's monotonic_time is not part of it)."""

    # Accepts ISO 8601 text such as "2026-12-17T06:03:28+00:00" or "2026-12-17 14:03:28".
    timestamp: datetime
    system: SystemInfo
    cpu: CpuInfo
    memory: MemoryInfo
    disk: DiskInfo
    network: NetworkInfo

    @field_validator("timestamp")
    @classmethod
    def assume_utc_if_no_timezone(cls, value: datetime) -> datetime:
        """Make every timestamp timezone-aware; one without a timezone is treated as UTC."""
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class MetricSnapshotResponse(MetricSnapshot):
    """A stored snapshot: the same fields the agent sent, plus its database id."""

    id: int


def snapshot_to_record(snapshot: MetricSnapshot) -> MetricSnapshotRecord:
    """Flatten the nested API snapshot into one database row. The id is assigned by PostgreSQL."""
    return MetricSnapshotRecord(
        timestamp=snapshot.timestamp,
        hostname=snapshot.system.hostname,
        os=snapshot.system.os,
        cpu_usage_percent=snapshot.cpu.usage_percent,
        logical_cores=snapshot.cpu.logical_cores,
        physical_cores=snapshot.cpu.physical_cores,
        load_1=snapshot.cpu.load_1,
        load_5=snapshot.cpu.load_5,
        load_15=snapshot.cpu.load_15,
        cpu_user_percent=snapshot.cpu.user_percent,
        cpu_system_percent=snapshot.cpu.system_percent,
        cpu_iowait_percent=snapshot.cpu.iowait_percent,
        cpu_steal_percent=snapshot.cpu.steal_percent,
        memory_total_gb=snapshot.memory.total_gb,
        memory_used_gb=snapshot.memory.used_gb,
        memory_available_gb=snapshot.memory.available_gb,
        memory_usage_percent=snapshot.memory.usage_percent,
        swap_total_gb=snapshot.memory.swap_total_gb,
        swap_used_gb=snapshot.memory.swap_used_gb,
        swap_usage_percent=snapshot.memory.swap_usage_percent,
        swap_in_mb_s=snapshot.memory.swap_in_mb_s,
        swap_out_mb_s=snapshot.memory.swap_out_mb_s,
        disk_path=snapshot.disk.path,
        disk_total_gb=snapshot.disk.total_gb,
        disk_used_gb=snapshot.disk.used_gb,
        disk_free_gb=snapshot.disk.free_gb,
        disk_usage_percent=snapshot.disk.usage_percent,
        disk_device=snapshot.disk.device,
        disk_read_mb_s=snapshot.disk.read_mb_s,
        disk_write_mb_s=snapshot.disk.write_mb_s,
        disk_read_iops=snapshot.disk.read_iops,
        disk_write_iops=snapshot.disk.write_iops,
        disk_inodes_total=snapshot.disk.inodes_total,
        disk_inodes_used=snapshot.disk.inodes_used,
        disk_inodes_usage_percent=snapshot.disk.inodes_usage_percent,
        network_bytes_sent=snapshot.network.bytes_sent,
        network_bytes_received=snapshot.network.bytes_received,
        elapsed_seconds=snapshot.network.elapsed_seconds,
        upload_mb_s=snapshot.network.upload_mb_s,
        download_mb_s=snapshot.network.download_mb_s,
        network_interfaces=(
            None
            if snapshot.network.interfaces is None
            else [interface.model_dump() for interface in snapshot.network.interfaces]
        ),
    )


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def receive_metrics(
    snapshot: MetricSnapshot, db: Annotated[Session, Depends(get_db)]
) -> dict[str, str]:
    """Validate a snapshot and store it in the metric_snapshots table."""
    record = snapshot_to_record(snapshot)

    try:
        db.add(record)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        # Full details go to the server log only; SQLAlchemy never includes the password.
        logger.exception("Could not save metric snapshot from host %r", snapshot.system.hostname)
        # The client gets a generic message with no SQL, table names or connection details.
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save the metric snapshot.",
        )

    return {"status": "accepted", "hostname": snapshot.system.hostname}


def record_to_response(record: MetricSnapshotRecord) -> MetricSnapshotResponse:
    """Rebuild the nested API structure from one flat database row."""
    return MetricSnapshotResponse(
        id=record.id,
        # Always report UTC, whatever timezone the database session uses.
        timestamp=record.timestamp.astimezone(timezone.utc),
        system=SystemInfo(hostname=record.hostname, os=record.os),
        cpu=CpuInfo(
            usage_percent=record.cpu_usage_percent,
            logical_cores=record.logical_cores,
            physical_cores=record.physical_cores,
            load_1=record.load_1,
            load_5=record.load_5,
            load_15=record.load_15,
            user_percent=record.cpu_user_percent,
            system_percent=record.cpu_system_percent,
            iowait_percent=record.cpu_iowait_percent,
            steal_percent=record.cpu_steal_percent,
        ),
        memory=MemoryInfo(
            total_gb=record.memory_total_gb,
            used_gb=record.memory_used_gb,
            available_gb=record.memory_available_gb,
            usage_percent=record.memory_usage_percent,
            swap_total_gb=record.swap_total_gb,
            swap_used_gb=record.swap_used_gb,
            swap_usage_percent=record.swap_usage_percent,
            swap_in_mb_s=record.swap_in_mb_s,
            swap_out_mb_s=record.swap_out_mb_s,
        ),
        disk=DiskInfo(
            path=record.disk_path,
            total_gb=record.disk_total_gb,
            used_gb=record.disk_used_gb,
            free_gb=record.disk_free_gb,
            usage_percent=record.disk_usage_percent,
            device=record.disk_device,
            read_mb_s=record.disk_read_mb_s,
            write_mb_s=record.disk_write_mb_s,
            read_iops=record.disk_read_iops,
            write_iops=record.disk_write_iops,
            inodes_total=record.disk_inodes_total,
            inodes_used=record.disk_inodes_used,
            inodes_usage_percent=record.disk_inodes_usage_percent,
        ),
        network=NetworkInfo(
            bytes_sent=record.network_bytes_sent,
            bytes_received=record.network_bytes_received,
            elapsed_seconds=record.elapsed_seconds,
            upload_mb_s=record.upload_mb_s,
            download_mb_s=record.download_mb_s,
            interfaces=record.network_interfaces,
        ),
    )


def newest_snapshots_query(limit: int, hostname: str | None) -> Select[tuple[MetricSnapshotRecord]]:
    """Build the query both GET endpoints share: the newest `limit` snapshots, newest first.

    Sharing one query keeps the hostname filter and ordering identical for both endpoints.
    id breaks ties between snapshots with the same timestamp, so the order is always stable.
    """
    statement = select(MetricSnapshotRecord)
    if hostname is not None:
        statement = statement.where(MetricSnapshotRecord.hostname == hostname)
    return statement.order_by(
        MetricSnapshotRecord.timestamp.desc(), MetricSnapshotRecord.id.desc()
    ).limit(limit)


def snapshots_in_window_query(
    hostname: str, start: datetime, end: datetime
) -> Select[tuple[MetricSnapshotRecord]]:
    """Build a query for one host's snapshots from `start` (inclusive) to `end` (exclusive), oldest first.

    Used for time-based analysis such as investigations ("the last 15 minutes on host X").
    A time window is more honest than "the last N rows": if the agent was offline, the window
    simply holds fewer snapshots instead of silently reaching back to older data.

    Both times must be timezone-aware. A naive datetime would be read in the database
    session's timezone, which is a classic source of off-by-hours bugs. The half-open range
    means consecutive windows never count the same snapshot twice. The query is served by the
    ix_metric_snapshots_hostname_timestamp index.
    """
    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError("start and end must be timezone-aware datetimes")
    if start >= end:
        raise ValueError("start must be before end")

    return (
        select(MetricSnapshotRecord)
        .where(
            MetricSnapshotRecord.hostname == hostname,
            MetricSnapshotRecord.timestamp >= start,
            MetricSnapshotRecord.timestamp < end,
        )
        .order_by(MetricSnapshotRecord.timestamp.asc(), MetricSnapshotRecord.id.asc())
    )


# Optional ?hostname=... filter shared by both GET endpoints. Empty text is rejected (422).
HostnameFilter = Annotated[
    str | None,
    Query(min_length=1, max_length=255, description="Only return snapshots from this host."),
]


@router.get("/latest")
def get_latest_metrics(
    db: Annotated[Session, Depends(get_db)], hostname: HostnameFilter = None
) -> MetricSnapshotResponse:
    """Return the most recent snapshot, optionally for one host. 404 if there is none."""
    record = db.scalars(newest_snapshots_query(limit=1, hostname=hostname)).first()
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No metric snapshots found."
        )
    return record_to_response(record)


@router.get("/history")
def get_metrics_history(
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[
        int,
        Query(ge=1, le=HISTORY_MAX_LIMIT, description="Number of most recent snapshots to return."),
    ] = HISTORY_DEFAULT_LIMIT,
    hostname: HostnameFilter = None,
) -> list[MetricSnapshotResponse]:
    """Return the most recent snapshots in chronological order (oldest first), for charts."""
    records = db.scalars(newest_snapshots_query(limit=limit, hostname=hostname)).all()
    # The query returns newest first (to pick the right window); charts need oldest first.
    return [record_to_response(record) for record in reversed(records)]
