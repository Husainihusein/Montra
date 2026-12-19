/** Health status helpers. The threshold values themselves come from the backend (GET /api/v1/thresholds). */

import type { Thresholds } from "@/api/types"

export type Status = "ok" | "warning" | "critical"

export type ThresholdMetric = keyof Thresholds

/**
 * Status for a usage percentage. A value exactly on a threshold counts as reaching it.
 * Mirrors status_for() in backend/app/thresholds.py.
 */
export function statusFor(thresholds: Thresholds, metric: ThresholdMetric, percent: number): Status {
  const { warning, critical } = thresholds[metric]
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
