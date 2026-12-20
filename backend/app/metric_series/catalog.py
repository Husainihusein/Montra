"""The metrics a series can be requested for: an allowlist of metric_snapshots columns.

Each metric is named after the column it reads, so the names match the `metric` of an
investigation's evidence references and the frontend's metric labels. A derived metric is
the per-snapshot sum of its source columns. In SQL, `a + b` is NULL when either side is NULL,
so a snapshot missing one source gives no value at all instead of half a value (the same rule
as the investigation engine's read + write combinations).

Not included: cumulative network byte counters (averaging them means nothing, and they reset),
elapsed_seconds, text columns, and the per-interface JSONB counters.
"""

from dataclasses import dataclass
from functools import reduce
from operator import add

from sqlalchemy import ColumnElement

from app.models import MetricSnapshotRecord


@dataclass(frozen=True)
class SeriesMetric:
    name: str
    unit: str | None
    # The metric_snapshots columns it is computed from: one for a stored metric, several
    # (summed per snapshot) for a derived one.
    sources: tuple[str, ...]

    @property
    def derived(self) -> bool:
        return self.sources != (self.name,)

    def expression(self) -> ColumnElement:
        """The SQL value of this metric for one snapshot (NULL when any source is NULL)."""
        columns = [getattr(MetricSnapshotRecord, source) for source in self.sources]
        return reduce(add, columns)


def _stored(name: str, unit: str | None) -> SeriesMetric:
    return SeriesMetric(name, unit, (name,))


_METRICS = (
    # CPU
    _stored("cpu_usage_percent", "%"),
    _stored("cpu_user_percent", "%"),
    _stored("cpu_system_percent", "%"),
    _stored("cpu_iowait_percent", "%"),
    _stored("cpu_steal_percent", "%"),
    _stored("load_1", None),
    _stored("load_5", None),
    _stored("load_15", None),
    _stored("logical_cores", "cpus"),
    # Memory
    _stored("memory_usage_percent", "%"),
    _stored("memory_total_gb", "GB"),
    _stored("memory_used_gb", "GB"),
    _stored("memory_available_gb", "GB"),
    _stored("swap_usage_percent", "%"),
    _stored("swap_total_gb", "GB"),
    _stored("swap_used_gb", "GB"),
    _stored("swap_in_mb_s", "MB/s"),
    _stored("swap_out_mb_s", "MB/s"),
    # Disk
    _stored("disk_usage_percent", "%"),
    _stored("disk_total_gb", "GB"),
    _stored("disk_used_gb", "GB"),
    _stored("disk_free_gb", "GB"),
    _stored("disk_read_mb_s", "MB/s"),
    _stored("disk_write_mb_s", "MB/s"),
    _stored("disk_read_iops", "IOPS"),
    _stored("disk_write_iops", "IOPS"),
    _stored("disk_inodes_total", "inodes"),
    _stored("disk_inodes_used", "inodes"),
    _stored("disk_inodes_usage_percent", "%"),
    # Network
    _stored("upload_mb_s", "MB/s"),
    _stored("download_mb_s", "MB/s"),
    # Derived (the iowait correlation finding cites disk_iops)
    SeriesMetric("disk_iops", "IOPS", ("disk_read_iops", "disk_write_iops")),
    SeriesMetric("disk_mb_s", "MB/s", ("disk_read_mb_s", "disk_write_mb_s")),
)

SERIES_METRICS: dict[str, SeriesMetric] = {metric.name: metric for metric in _METRICS}
