/**
 * Turns a metric series response into rows a chart can draw, without inventing measurements:
 *
 * - A missing value stays null (the line breaks there); it is never 0 and never interpolated.
 * - Reporting gaps come from the server's `gaps` (the same rules as the investigation), not from
 *   guessing at intervals. A "break" row inside a gap, with every value null, stops a line from
 *   being drawn across it.
 * - A value with no neighbour to connect to is flagged, so the chart can draw it as a dot
 *   (a line needs two points, so it would otherwise disappear).
 */

import type { BucketStats, MetricSeriesResponse } from "@/api/types"

/** One actual snapshot. */
export interface RawRow {
  kind: "raw"
  /** Snapshot time in ms since the epoch (UTC); JavaScript drops the microseconds. */
  time: number
  snapshotId: number
  values: Record<string, number | null>
}

/** One bucket, drawn at its midpoint. */
export interface BucketRow {
  kind: "bucket"
  time: number
  start: number
  end: number
  /** Snapshots stored in the bucket, with or without the metrics. */
  samples: number
  /** Snapshots a healthy agent would send in the bucket: max(1, floor(length / interval)). */
  expectedSamples: number
  values: Record<string, BucketStats>
}

/** Inserted inside a reporting gap: every value null, so no line is drawn across the gap. */
export interface BreakRow {
  kind: "break"
  time: number
}

export type ChartRow = RawRow | BucketRow | BreakRow

export interface GapSpan {
  start: number
  end: number
  seconds: number
}

export interface SeriesChartData {
  resolution: MetricSeriesResponse["resolution"]
  bucketSeconds: number | null
  /** The requested window [start, end) in ms: the x axis always shows all of it. */
  domain: [number, number]
  rows: ChartRow[]
  /** Snapshots stored in the window, and how many a healthy agent would have sent. */
  samples: number
  expectedSamples: number
  /** The gaps the response listed (at most 500, the largest). */
  gaps: GapSpan[]
  /** Every gap, listed or not. */
  gapCount: number
  totalGapSeconds: number
  gapsTruncated: boolean
}

export interface ChartDataOptions {
  /**
   * Only used when the response listed fewer gaps than exist (gaps_truncated) and the data is
   * raw: consecutive snapshots further apart than this also get a break, so an unlisted gap is
   * never bridged. The investigation's gap_factor x expected interval (18 s by default).
   */
  fallbackGapSeconds?: number
}

const midpoint = (start: number, end: number) => start + (end - start) / 2

/**
 * Chart rows for a series response, oldest first.
 *
 * Raw: one row per snapshot, and a break in every listed gap.
 * Bucketed: one row per bucket (empty buckets have null values, so lines break there). A break
 * is added only for gaps at least one bucket long: a gap that size can fall across two buckets
 * that both have data, and the line must not join them. Shorter gaps stay visible as shaded
 * gaps and in each bucket's sample count, without cutting the line into fragments.
 */
export function toChartData(response: MetricSeriesResponse, options: ChartDataOptions = {}): SeriesChartData {
  const gaps = response.gaps.map((gap) => ({ start: Date.parse(gap.start), end: Date.parse(gap.end), seconds: gap.seconds }))
  const breaks: BreakRow[] = []
  let rows: ChartRow[]

  if (response.resolution === "raw") {
    rows = response.points.map((point) => ({
      kind: "raw" as const,
      time: Date.parse(point.timestamp),
      snapshotId: point.snapshot_id,
      values: point.values,
    }))
    for (const gap of gaps) breaks.push({ kind: "break", time: midpoint(gap.start, gap.end) })
    if (response.gaps_truncated && options.fallbackGapSeconds !== undefined) {
      const limit = options.fallbackGapSeconds * 1000
      for (let index = 1; index < rows.length; index += 1) {
        const [earlier, later] = [rows[index - 1].time, rows[index].time]
        if (later - earlier > limit) breaks.push({ kind: "break", time: midpoint(earlier, later) })
      }
    }
  } else {
    const interval = response.expected_interval_seconds
    rows = response.points.map((point) => {
      const start = Date.parse(point.start)
      const end = Date.parse(point.end)
      return {
        kind: "bucket" as const,
        time: midpoint(start, end),
        start,
        end,
        samples: point.samples,
        expectedSamples: Math.max(1, Math.floor((end - start) / 1000 / interval)),
        values: point.values,
      }
    })
    for (const gap of gaps) {
      if (gap.seconds >= response.bucket_seconds) breaks.push({ kind: "break", time: midpoint(gap.start, gap.end) })
    }
  }

  // Stable sort: snapshots with equal times keep the API's order.
  const merged = [...rows, ...breaks].sort((a, b) => a.time - b.time)
  return {
    resolution: response.resolution,
    bucketSeconds: response.bucket_seconds,
    domain: [Date.parse(response.start), Date.parse(response.end)],
    rows: merged,
    samples: response.samples,
    expectedSamples: response.expected_samples,
    gaps,
    gapCount: response.gap_count,
    totalGapSeconds: response.total_gap_seconds,
    gapsTruncated: response.gaps_truncated,
  }
}

/** The value a line is drawn through: a snapshot's value or a bucket's average; else null. */
export function rowValue(row: ChartRow, metric: string): number | null {
  if (row.kind === "raw") return row.values[metric] ?? null
  if (row.kind === "bucket") return row.values[metric]?.avg ?? null
  return null
}

/** A bucket's lowest and highest value (the band around its average); null otherwise. */
export function rowRange(row: ChartRow, metric: string): [number, number] | null {
  if (row.kind !== "bucket") return null
  const stats = row.values[metric]
  return stats && stats.min !== null && stats.max !== null ? [stats.min, stats.max] : null
}

/**
 * Why a row has no value for a metric: no snapshots at all (a gap or an empty bucket), or
 * snapshots that did not record this metric. Null when there is a value.
 */
export function missingReason(row: ChartRow, metric: string): "no-snapshots" | "not-recorded" | null {
  if (rowValue(row, metric) !== null) return null
  if (row.kind === "break") return "no-snapshots"
  if (row.kind === "bucket" && row.samples === 0) return "no-snapshots"
  return "not-recorded"
}

/** Indexes of rows whose value has no neighbouring value to join, so it must be drawn as a dot. */
export function isolatedRows(rows: ChartRow[], metric: string): Set<number> {
  const isolated = new Set<number>()
  rows.forEach((row, index) => {
    if (rowValue(row, metric) === null) return
    const before = index > 0 ? rowValue(rows[index - 1], metric) : null
    const after = index < rows.length - 1 ? rowValue(rows[index + 1], metric) : null
    if (before === null && after === null) isolated.add(index)
  })
  return isolated
}

/** The largest value drawn for these metrics (bucket maxima included), or 0 when there is none. */
export function largestValue(rows: ChartRow[], metrics: string[]): number {
  let largest = 0
  for (const row of rows) {
    for (const metric of metrics) {
      const value = rowRange(row, metric)?.[1] ?? rowValue(row, metric)
      if (value !== null && value > largest) largest = value
    }
  }
  return largest
}
