import type { BucketSeriesPoint, MetricSeriesResponse, RawSeriesPoint, SeriesGap, SeriesMetricInfo } from "@/api/types"

/**
 * Builders for GET /api/v1/metrics/series responses, shaped exactly like the backend's
 * (backend/app/metric_series/schemas.py). Typed as the API types, so a field the backend
 * adds or renames shows up here as a type error.
 */

export const SERIES_START = "2026-12-19T10:00:00Z"
const START_MS = Date.parse(SERIES_START)

/** ISO time `seconds` after SERIES_START, with microseconds kept when given. */
export function isoAt(seconds: number): string {
  const whole = Math.floor(seconds)
  const micros = Math.round((seconds - whole) * 1_000_000)
  const base = new Date(START_MS + whole * 1000).toISOString().replace(".000Z", "")
  return micros ? `${base}.${String(micros).padStart(6, "0")}Z` : `${base}Z`
}

export function metricInfo(name: SeriesMetricInfo["name"], overrides: Partial<SeriesMetricInfo> = {}): SeriesMetricInfo {
  return { name, unit: "%", derived: false, available: 0, ...overrides }
}

export function rawPoint(snapshotId: number, seconds: number, values: RawSeriesPoint["values"]): RawSeriesPoint {
  return { timestamp: isoAt(seconds), snapshot_id: snapshotId, values }
}

export function gapAt(startSeconds: number, endSeconds: number): SeriesGap {
  return { start: isoAt(startSeconds), end: isoAt(endSeconds), seconds: endSeconds - startSeconds }
}

const BASE = {
  hostname: "montra-dev",
  start: SERIES_START,
  expected_interval_seconds: 6,
  gap_count: 0,
  total_gap_seconds: 0,
  gaps_truncated: false,
  gaps: [] as SeriesGap[],
}

/** A raw response over [SERIES_START, SERIES_START + endSeconds). */
export function rawSeries(
  points: RawSeriesPoint[],
  overrides: Partial<Extract<MetricSeriesResponse, { resolution: "raw" }>> & { endSeconds?: number } = {},
): Extract<MetricSeriesResponse, { resolution: "raw" }> {
  const { endSeconds = 900, ...rest } = overrides
  return {
    ...BASE,
    end: isoAt(endSeconds),
    expected_samples: Math.max(1, Math.floor(endSeconds / 6)),
    samples: points.length,
    metrics: [metricInfo("cpu_usage_percent", { available: points.length })],
    resolution: "raw",
    bucket_seconds: null,
    points,
    ...rest,
  }
}

/** A bucket from `startSeconds`, `bucketSeconds` long, with stats per metric. */
export function bucket(
  startSeconds: number,
  bucketSeconds: number,
  samples: number,
  values: BucketSeriesPoint["values"],
): BucketSeriesPoint {
  return { start: isoAt(startSeconds), end: isoAt(startSeconds + bucketSeconds), samples, values }
}

export function stats(avg: number | null, min: number | null, max: number | null, count: number) {
  return { avg, min, max, count }
}

export function bucketedSeries(
  points: BucketSeriesPoint[],
  bucketSeconds: number,
  overrides: Partial<Extract<MetricSeriesResponse, { resolution: "bucketed" }>> & { endSeconds?: number } = {},
): Extract<MetricSeriesResponse, { resolution: "bucketed" }> {
  const { endSeconds = points.length * bucketSeconds, ...rest } = overrides
  return {
    ...BASE,
    end: isoAt(endSeconds),
    expected_samples: Math.max(1, Math.floor(endSeconds / 6)),
    samples: points.reduce((total, point) => total + point.samples, 0),
    metrics: [metricInfo("cpu_usage_percent")],
    resolution: "bucketed",
    bucket_seconds: bucketSeconds,
    points,
    ...rest,
  }
}
