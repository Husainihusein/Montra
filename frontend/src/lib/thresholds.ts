/** Health thresholds, kept in one place so tiles, badges and tests agree. */

export type Status = "ok" | "warning" | "critical"

export type ThresholdMetric = "cpu" | "memory" | "disk"

export const THRESHOLDS: Record<ThresholdMetric, { warning: number; critical: number }> = {
  cpu: { warning: 75, critical: 90 },
  memory: { warning: 80, critical: 90 },
  disk: { warning: 80, critical: 90 },
}

/** Status for a usage percentage. A value exactly on a threshold counts as reaching it. */
export function statusFor(metric: ThresholdMetric, percent: number): Status {
  const { warning, critical } = THRESHOLDS[metric]
  if (percent >= critical) return "critical"
  if (percent >= warning) return "warning"
  return "ok"
}

/** A host whose newest snapshot is older than this is shown as stale. */
export const STALE_AFTER_SECONDS = 30

export function isStale(isoTimestamp: string, now: number = Date.now()): boolean {
  return now - Date.parse(isoTimestamp) > STALE_AFTER_SECONDS * 1000
}

/** Fill colour for a usage meter: the series colour normally, the status colour when unhealthy. */
export function meterColorClass(status: Status): string {
  if (status === "critical") return "bg-status-critical"
  if (status === "warning") return "bg-status-warning"
  return "bg-chart-1"
}
