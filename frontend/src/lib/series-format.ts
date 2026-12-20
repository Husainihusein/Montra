/**
 * Formatting for metric series charts, driven by the unit the series API reports for each
 * metric (backend/app/metric_series/catalog.py). A missing value is always "Not recorded",
 * never 0. Reuses the dashboard's formatters, so the same value reads the same everywhere.
 */

import { formatGb, formatPercent, formatThroughput, throughputAxis } from "@/lib/format"

export const NOT_RECORDED = "Not recorded"

function plainNumber(value: number, maximumFractionDigits = 2): string {
  return value.toLocaleString(undefined, { maximumFractionDigits })
}

/** A value with its unit, as shown in tooltips, captions and the data table. */
export function formatSeriesValue(value: number | null, unit: string | null): string {
  if (value === null) return NOT_RECORDED
  switch (unit) {
    case "%":
      return formatPercent(value)
    case "GB":
      return formatGb(value)
    case "MB/s":
      return formatThroughput(value)
    case null:
      return plainNumber(value)
    case "IOPS":
      // Two decimals for small rates, so 9.975 reads 9.98 (as the finding's evidence rounds it).
      return `${plainNumber(value, Math.abs(value) < 100 ? 2 : 1)} IOPS`
    default:
      // inodes, cpus and any unit added later: the number and the unit as the API named it.
      return `${plainNumber(value)} ${unit}`
  }
}

/** Short axis numbers: 950, 9.5k, 1.2M (inode counts reach millions). */
function compactNumber(value: number): string {
  const magnitude = Math.abs(value)
  if (magnitude >= 1_000_000) return `${plainNumber(value / 1_000_000, 1)}M`
  if (magnitude >= 10_000) return `${plainNumber(value / 1000, 1)}k`
  return plainNumber(value, magnitude >= 10 ? 0 : 1)
}

export interface SeriesAxis {
  /** Unit printed beside the axis; for throughput it follows the largest value (KB/s or MB/s). */
  unit: string | null
  formatTick: (value: number) => string
  /** Percentages always use 0–100; everything else starts at 0 and fits the data. */
  domain: [number, number | "auto"]
}

/** How to draw the y axis for one unit group. `maxValue` is the largest value on screen. */
export function seriesAxis(unit: string | null, maxValue: number): SeriesAxis {
  switch (unit) {
    case "%":
      return { unit: "%", formatTick: (value) => `${plainNumber(value, 0)}%`, domain: [0, 100] }
    case "MB/s": {
      const axis = throughputAxis(maxValue)
      return { unit: axis.unit, formatTick: axis.formatTick, domain: [0, "auto"] }
    }
    default:
      return { unit, formatTick: compactNumber, domain: [0, "auto"] }
  }
}

/** A length of time for gap descriptions: "45 s", "3 min 20 s", "2 h 5 min", "3 d 4 h". */
export function formatDuration(seconds: number): string {
  const total = Math.round(seconds)
  if (total < 60) return `${total} s`
  const days = Math.floor(total / 86_400)
  const hours = Math.floor((total % 86_400) / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const rest = total % 60
  const parts =
    days > 0 ? [[days, "d"], [hours, "h"]] : hours > 0 ? [[hours, "h"], [minutes, "min"]] : [[minutes, "min"], [rest, "s"]]
  return parts
    .filter(([value], index) => index === 0 || value !== 0)
    .map(([value, unit]) => `${value} ${unit}`)
    .join(" ")
}

const HOUR_MS = 3_600_000
const DAY_MS = 24 * HOUR_MS

/**
 * Time-axis labels in local time, detailed enough for the span shown: seconds for up to an
 * hour, minutes up to a day, and the date as well beyond that (a 24-hour window shown with
 * context covers three days).
 */
export function timeTickFormatter(spanMs: number): (timeMs: number) => string {
  if (spanMs <= HOUR_MS) {
    return (timeMs) =>
      new Date(timeMs).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false })
  }
  if (spanMs <= DAY_MS) {
    return (timeMs) => new Date(timeMs).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false })
  }
  return (timeMs) =>
    new Date(timeMs).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false })
}
