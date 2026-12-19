/** Display formatting for metric values. Missing values render as an em dash. */

export const MISSING = "—"

export function formatPercent(value: number | null | undefined): string {
  if (value == null) return MISSING
  return `${value.toFixed(1)}%`
}

/** Memory and disk sizes arrive from the agent in GB (GiB, base 1024). */
export function formatGb(value: number | null | undefined): string {
  if (value == null) return MISSING
  return `${value >= 100 ? value.toFixed(0) : value.toFixed(1)} GB`
}

/**
 * Network throughput, same rule as the agent's terminal report:
 * below 1 MB/s show KB/s (1 MB = 1000 KB), otherwise MB/s, two decimals.
 */
export function formatThroughput(mbPerSecond: number | null | undefined): string {
  if (mbPerSecond == null) return MISSING
  if (mbPerSecond < 1) return `${(mbPerSecond * 1000).toFixed(2)} KB/s`
  return `${mbPerSecond.toFixed(2)} MB/s`
}

const BYTE_UNITS = ["B", "KB", "MB", "GB", "TB", "PB"]

/** Byte counters, in decimal units to match the MB/s throughput figures. */
export function formatBytes(bytes: number | null | undefined): string {
  if (bytes == null) return MISSING
  let value = bytes
  let unit = 0
  while (value >= 1000 && unit < BYTE_UNITS.length - 1) {
    value /= 1000
    unit += 1
  }
  return unit === 0 ? `${value} B` : `${value.toFixed(1)} ${BYTE_UNITS[unit]}`
}

/** "just now", "12s ago", "4m ago", "3h ago", "2d ago". */
export function formatRelativeTime(isoTimestamp: string, now: number = Date.now()): string {
  const seconds = Math.max(0, Math.round((now - Date.parse(isoTimestamp)) / 1000))
  if (seconds < 2) return "just now"
  if (seconds < 60) return `${seconds}s ago`
  const minutes = Math.floor(seconds / 60)
  if (minutes < 60) return `${minutes}m ago`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours}h ago`
  return `${Math.floor(hours / 24)}d ago`
}

/** Local wall-clock time, e.g. "14:03:28" (the API sends UTC; the browser shows local). */
export function formatClockTime(timeMs: number): string {
  return new Date(timeMs).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  })
}

/** Local date and time, e.g. "18 Dec 2026, 14:03:28", for tooltips and tables. */
export function formatDateTime(timeMs: number): string {
  return new Date(timeMs).toLocaleString([], {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  })
}

/** The unit a throughput chart axis uses, and how to label its ticks (values are in MB/s). */
export interface ThroughputAxis {
  unit: "KB/s" | "MB/s"
  formatTick: (mbPerSecond: number) => string
}

function compactNumber(value: number): string {
  if (value === 0) return "0"
  return value >= 10 ? value.toFixed(0) : value.toFixed(1)
}

/**
 * Choose the axis unit from the largest value on screen, using the same boundary as
 * formatThroughput: under 1 MB/s the axis reads in KB/s (so 0.012 MB/s is "12", not
 * "0.0"), otherwise in MB/s.
 */
export function throughputAxis(maxMbPerSecond: number): ThroughputAxis {
  if (maxMbPerSecond < 1) {
    return { unit: "KB/s", formatTick: (value) => compactNumber(value * 1000) }
  }
  return { unit: "MB/s", formatTick: compactNumber }
}
