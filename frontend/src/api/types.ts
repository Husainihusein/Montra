/**
 * Types mirroring the backend's Pydantic response model (MetricSnapshotResponse in
 * backend/app/metrics.py). Keep these in step with the backend when fields change.
 *
 * Fields marked "investigation metric" were added for the investigation engine. The backend
 * always returns them, as null when unavailable (older agent, unsupported platform, first
 * sample); null never means 0. They are optional here because the dashboard does not use
 * them yet.
 */

export interface SystemInfo {
  hostname: string
  os: string
}

export interface CpuInfo {
  usage_percent: number
  logical_cores: number
  /** Null when the machine cannot report physical cores (some VMs). */
  physical_cores: number | null
  /** Investigation metric: load average over 1/5/15 minutes. */
  load_1?: number | null
  load_5?: number | null
  load_15?: number | null
  /** Investigation metric: share of CPU time by kind, 0–100. */
  user_percent?: number | null
  system_percent?: number | null
  iowait_percent?: number | null
  steal_percent?: number | null
}

export interface MemoryInfo {
  total_gb: number
  used_gb: number
  available_gb: number
  usage_percent: number
  /** Investigation metric: 0 means no swap is configured (then swap_usage_percent is null). */
  swap_total_gb?: number | null
  swap_used_gb?: number | null
  swap_usage_percent?: number | null
  /** Investigation metric: MB/s (1 MB = 1,000,000 bytes). */
  swap_in_mb_s?: number | null
  swap_out_mb_s?: number | null
}

export interface DiskInfo {
  path: string
  total_gb: number
  used_gb: number
  free_gb: number
  usage_percent: number
  /** Investigation metric: kernel name of the block device holding `path`, e.g. "sda1". */
  device?: string | null
  read_mb_s?: number | null
  write_mb_s?: number | null
  read_iops?: number | null
  write_iops?: number | null
  inodes_total?: number | null
  inodes_used?: number | null
  inodes_usage_percent?: number | null
}

/** Investigation metric: errors and dropped packets on one interface during a sample. */
export interface NetworkInterfaceInfo {
  name: string
  errors_in: number | null
  errors_out: number | null
  drops_in: number | null
  drops_out: number | null
}

export interface NetworkInfo {
  bytes_sent: number
  bytes_received: number
  /** Null on an agent's first snapshot, or when throughput could not be calculated. */
  elapsed_seconds: number | null
  upload_mb_s: number | null
  download_mb_s: number | null
  /** Investigation metric: null when not reported; [] when no interface qualified. */
  interfaces?: NetworkInterfaceInfo[] | null
}

export interface MetricSnapshot {
  id: number
  /** ISO 8601 UTC, e.g. "2026-12-18T03:43:42Z". */
  timestamp: string
  system: SystemInfo
  cpu: CpuInfo
  memory: MemoryInfo
  disk: DiskInfo
  network: NetworkInfo
}

/** Usage percentages at which a metric becomes a warning, then critical (backend/app/thresholds.py). */
export interface Threshold {
  warning: number
  critical: number
}

/** GET /api/v1/thresholds: the backend is the single source of truth for health limits. */
export interface Thresholds {
  cpu: Threshold
  memory: Threshold
  disk: Threshold
}
