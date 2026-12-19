import { getJson } from "@/api/client"
import type { MetricSnapshot } from "@/api/types"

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
