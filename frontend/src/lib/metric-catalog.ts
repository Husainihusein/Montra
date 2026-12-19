/**
 * Readable names for the stored metrics (metric_snapshots columns) that findings refer to.
 * Display only: an unlisted metric falls back to its raw name, and the raw name is always
 * shown alongside, so nothing depends on this list being complete.
 */
const METRIC_LABELS: Record<string, string> = {
  cpu_usage_percent: "CPU usage",
  cpu_user_percent: "CPU user time",
  cpu_system_percent: "CPU system time",
  cpu_iowait_percent: "CPU iowait",
  cpu_steal_percent: "CPU steal",
  load_1: "Load average (1 min)",
  load_5: "Load average (5 min)",
  load_15: "Load average (15 min)",
  logical_cores: "Logical CPUs",
  memory_usage_percent: "Memory usage",
  memory_available_gb: "Memory available",
  swap_total_gb: "Swap size",
  swap_used_gb: "Swap used",
  swap_usage_percent: "Swap usage",
  swap_in_mb_s: "Swap-in rate",
  swap_out_mb_s: "Swap-out rate",
  disk_usage_percent: "Disk usage",
  disk_used_gb: "Disk used",
  disk_free_gb: "Disk free",
  disk_total_gb: "Disk size",
  disk_read_mb_s: "Disk read rate",
  disk_write_mb_s: "Disk write rate",
  disk_read_iops: "Disk read operations",
  disk_write_iops: "Disk write operations",
  disk_iops: "Disk operations (read + write)",
  disk_inodes_total: "Inodes total",
  disk_inodes_used: "Inodes used",
  disk_inodes_usage_percent: "Inode usage",
  network_interfaces: "Per-interface network counters",
}

export function metricLabel(metric: string): string {
  return METRIC_LABELS[metric] ?? metric
}
