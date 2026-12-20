import { getJson } from "@/api/client"
import type { MetricSeriesResponse, MetricSnapshot, SeriesMetric } from "@/api/types"

const BASE = "/api/v1/metrics"

function withQuery(path: string, params: Record<string, string | number | undefined>): string {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") query.set(key, String(value))
  }
  const text = query.toString()
  return text ? `${path}?${text}` : path
}

/** GET /api/v1/metrics/latest. Rejects with ApiError(404) when no snapshots exist. */
export function getLatestSnapshot(hostname?: string, signal?: AbortSignal) {
  return getJson<MetricSnapshot>(withQuery(`${BASE}/latest`, { hostname }), signal)
}

/** GET /api/v1/metrics/history: the newest `limit` snapshots, oldest first. */
export function getMetricHistory(
  options: { limit: number; hostname?: string },
  signal?: AbortSignal,
) {
  return getJson<MetricSnapshot[]>(withQuery(`${BASE}/history`, options), signal)
}

/** Every metric the series endpoint accepts. A Record, so TypeScript flags a missing or extra name. */
const SERIES_METRICS: Record<SeriesMetric, true> = {
  cpu_usage_percent: true,
  cpu_user_percent: true,
  cpu_system_percent: true,
  cpu_iowait_percent: true,
  cpu_steal_percent: true,
  load_1: true,
  load_5: true,
  load_15: true,
  logical_cores: true,
  memory_usage_percent: true,
  memory_total_gb: true,
  memory_used_gb: true,
  memory_available_gb: true,
  swap_usage_percent: true,
  swap_total_gb: true,
  swap_used_gb: true,
  swap_in_mb_s: true,
  swap_out_mb_s: true,
  disk_usage_percent: true,
  disk_total_gb: true,
  disk_used_gb: true,
  disk_free_gb: true,
  disk_read_mb_s: true,
  disk_write_mb_s: true,
  disk_read_iops: true,
  disk_write_iops: true,
  disk_inodes_total: true,
  disk_inodes_used: true,
  disk_inodes_usage_percent: true,
  upload_mb_s: true,
  download_mb_s: true,
  disk_iops: true,
  disk_mb_s: true,
}

/** Whether a metric name (e.g. an evidence reference's `metric`) can be charted. */
export function isSeriesMetric(name: string | null | undefined): name is SeriesMetric {
  return name != null && Object.hasOwn(SERIES_METRICS, name)
}

export interface MetricSeriesParams {
  hostname: string
  /** 1 to 8 distinct metrics. */
  metrics: SeriesMetric[]
  /** Window start (inclusive) and end (exclusive), ISO 8601 with a timezone. */
  start: string
  end: string
  /** 10 to 2000; the backend defaults to 500. Larger windows come back bucketed. */
  maxPoints?: number
}

/**
 * GET /api/v1/metrics/series. `metric` is repeated once per metric. URLSearchParams encodes
 * "+" in offsets such as +08:00, which would otherwise arrive as a space.
 */
export function getMetricSeries(params: MetricSeriesParams, signal?: AbortSignal) {
  const query = new URLSearchParams({ hostname: params.hostname })
  for (const metric of params.metrics) query.append("metric", metric)
  query.set("start", params.start)
  query.set("end", params.end)
  if (params.maxPoints !== undefined) query.set("max_points", String(params.maxPoints))
  return getJson<MetricSeriesResponse>(`${BASE}/series?${query.toString()}`, signal)
}
