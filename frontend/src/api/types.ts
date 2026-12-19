/**
 * Types mirroring the backend's Pydantic response model (MetricSnapshotResponse in
 * backend/app/metrics.py). Keep these in step with the backend when fields change.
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
}

export interface MemoryInfo {
  total_gb: number
  used_gb: number
  available_gb: number
  usage_percent: number
}

export interface DiskInfo {
  path: string
  total_gb: number
  used_gb: number
  free_gb: number
  usage_percent: number
}

export interface NetworkInfo {
  bytes_sent: number
  bytes_received: number
  /** Null on an agent's first snapshot, or when throughput could not be calculated. */
  elapsed_seconds: number | null
  upload_mb_s: number | null
  download_mb_s: number | null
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
