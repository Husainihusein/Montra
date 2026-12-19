"""SQLAlchemy database models (tables).

Not to be confused with the Pydantic models in metrics.py, which describe API request bodies.
"""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Float, Identity, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Server(Base):
    """A monitored server. Mirrors the existing `servers` table exactly; do not change it here
    without also writing a migration."""

    __tablename__ = "servers"

    # GENERATED ALWAYS AS IDENTITY: PostgreSQL always assigns the id itself.
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    hostname: Mapped[str] = mapped_column(String(255))
    # 45 characters fits the longest IPv6 address text.
    ip_address: Mapped[str | None] = mapped_column(String(45))
    operating_system: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP")
    )


class MetricSnapshotRecord(Base):
    """One stored monitoring snapshot: a flattened copy of the agent's nested snapshot."""

    __tablename__ = "metric_snapshots"
    # Serves "snapshots for one host, ordered by time" (history and investigation windows).
    # Created by migration 0003; declared here too so autogenerate does not try to drop it.
    __table_args__ = (
        Index("ix_metric_snapshots_hostname_timestamp", "hostname", "timestamp"),
    )

    # BigInteger because every agent adds a row every few seconds.
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    # System
    hostname: Mapped[str] = mapped_column(String(255))
    os: Mapped[str] = mapped_column(String(255))

    # CPU
    cpu_usage_percent: Mapped[float] = mapped_column(Float)
    logical_cores: Mapped[int] = mapped_column(Integer)
    physical_cores: Mapped[int | None] = mapped_column(Integer)
    # Added by migration 0004. Every column from here on is nullable: older agents do not
    # send these values, and NULL means "not available", never 0.
    load_1: Mapped[float | None] = mapped_column(Float)
    load_5: Mapped[float | None] = mapped_column(Float)
    load_15: Mapped[float | None] = mapped_column(Float)
    cpu_user_percent: Mapped[float | None] = mapped_column(Float)
    cpu_system_percent: Mapped[float | None] = mapped_column(Float)
    cpu_iowait_percent: Mapped[float | None] = mapped_column(Float)
    cpu_steal_percent: Mapped[float | None] = mapped_column(Float)

    # Memory (GB)
    memory_total_gb: Mapped[float] = mapped_column(Float)
    memory_used_gb: Mapped[float] = mapped_column(Float)
    memory_available_gb: Mapped[float] = mapped_column(Float)
    memory_usage_percent: Mapped[float] = mapped_column(Float)
    swap_total_gb: Mapped[float | None] = mapped_column(Float)
    swap_used_gb: Mapped[float | None] = mapped_column(Float)
    swap_usage_percent: Mapped[float | None] = mapped_column(Float)
    swap_in_mb_s: Mapped[float | None] = mapped_column(Float)
    swap_out_mb_s: Mapped[float | None] = mapped_column(Float)

    # Disk (GB)
    disk_path: Mapped[str] = mapped_column(String(255))
    disk_total_gb: Mapped[float] = mapped_column(Float)
    disk_used_gb: Mapped[float] = mapped_column(Float)
    disk_free_gb: Mapped[float] = mapped_column(Float)
    disk_usage_percent: Mapped[float] = mapped_column(Float)
    disk_device: Mapped[str | None] = mapped_column(String(255))
    disk_read_mb_s: Mapped[float | None] = mapped_column(Float)
    disk_write_mb_s: Mapped[float | None] = mapped_column(Float)
    disk_read_iops: Mapped[float | None] = mapped_column(Float)
    disk_write_iops: Mapped[float | None] = mapped_column(Float)
    disk_inodes_total: Mapped[int | None] = mapped_column(BigInteger)
    disk_inodes_used: Mapped[int | None] = mapped_column(BigInteger)
    disk_inodes_usage_percent: Mapped[float | None] = mapped_column(Float)

    # Network: byte counters grow past 2^31 (~2 GB), so they need BigInteger.
    network_bytes_sent: Mapped[int] = mapped_column(BigInteger)
    network_bytes_received: Mapped[int] = mapped_column(BigInteger)
    # Null on an agent's first snapshot, or when throughput could not be calculated.
    elapsed_seconds: Mapped[float | None] = mapped_column(Float)
    upload_mb_s: Mapped[float | None] = mapped_column(Float)
    download_mb_s: Mapped[float | None] = mapped_column(Float)
    # Per-interface errors/drops: a variable-length list always read with its snapshot, so
    # JSONB instead of a child table. none_as_null stores Python None as SQL NULL, not JSON null.
    network_interfaces: Mapped[list[dict] | None] = mapped_column(JSONB(none_as_null=True))
