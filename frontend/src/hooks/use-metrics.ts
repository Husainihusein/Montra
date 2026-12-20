import { keepPreviousData, useQuery } from "@tanstack/react-query"

import { getLatestSnapshot, getMetricHistory, getMetricSeries, type MetricSeriesParams } from "@/api/metrics"

/** Refresh interval in milliseconds; 0 turns polling off. */
export type RefreshInterval = 0 | 5000 | 10000 | 30000

function pollEvery(intervalMs: RefreshInterval): number | false {
  return intervalMs > 0 ? intervalMs : false
}

export const metricKeys = {
  all: ["metrics"] as const,
  latest: (hostname?: string) => ["metrics", "latest", hostname ?? null] as const,
  history: (hostname: string, limit: number) => ["metrics", "history", hostname, limit] as const,
  series: (params: MetricSeriesParams) =>
    ["metrics", "series", params.hostname, params.metrics, params.start, params.end, params.maxPoints ?? null] as const,
}

/**
 * Which host to show. Until a host is known, this asks /latest (all hosts) and keeps
 * polling while there is no data. Once found, the host is fixed, so the dashboard does
 * not jump between machines when several agents report.
 */
export function useDefaultHost(refreshInterval: RefreshInterval) {
  return useQuery({
    queryKey: metricKeys.latest(),
    queryFn: ({ signal }) => getLatestSnapshot(undefined, signal),
    select: (snapshot) => snapshot.system.hostname,
    staleTime: Infinity,
    refetchInterval: (query) => (query.state.data ? false : pollEvery(refreshInterval || 5000)),
  })
}

/** The newest snapshot for one host, refreshed every `refreshInterval`. */
export function useLatestSnapshot(hostname: string | undefined, refreshInterval: RefreshInterval) {
  return useQuery({
    queryKey: metricKeys.latest(hostname),
    queryFn: ({ signal }) => getLatestSnapshot(hostname, signal),
    enabled: hostname !== undefined,
    refetchInterval: pollEvery(refreshInterval),
  })
}

/** The newest `limit` snapshots for one host, oldest first, refreshed every `refreshInterval`. */
export function useMetricHistory(
  hostname: string | undefined,
  limit: number,
  refreshInterval: RefreshInterval,
) {
  return useQuery({
    queryKey: metricKeys.history(hostname ?? "", limit),
    queryFn: ({ signal }) => getMetricHistory({ limit, hostname }, signal),
    enabled: hostname !== undefined,
    refetchInterval: pollEvery(refreshInterval),
    // Keep showing the old chart while a new time range loads, instead of flashing empty.
    placeholderData: keepPreviousData,
  })
}

/**
 * How long a series counts as fresh. Not Infinity: even a window in the past can still change,
 * because a snapshot's timestamp comes from the agent's clock, so a late delivery (or an
 * agent clock running behind) adds rows to a window that has already ended.
 */
export const SERIES_STALE_TIME_MS = 60_000

export interface MetricSeriesOptions {
  refreshInterval?: RefreshInterval
  /** Overrides the app-wide retry rule, e.g. retryUnlessClientError; omitted keeps the default. */
  retry?: (failureCount: number, error: Error) => boolean
}

/**
 * One host's metrics over a window (raw snapshots or buckets). Disabled until `params` is
 * given. Metrics are sorted, so the same set in any order shares one cache entry. No polling
 * unless `refreshInterval` is set (e.g. for a window that ends now).
 */
export function useMetricSeries(params: MetricSeriesParams | undefined, options: MetricSeriesOptions = {}) {
  const normalized = params && { ...params, metrics: [...params.metrics].sort() }
  return useQuery({
    queryKey: normalized ? metricKeys.series(normalized) : ["metrics", "series", null],
    queryFn: ({ signal }) => getMetricSeries(normalized!, signal),
    enabled: normalized !== undefined && normalized.metrics.length > 0,
    staleTime: SERIES_STALE_TIME_MS,
    refetchInterval: pollEvery(options.refreshInterval ?? 0),
    placeholderData: keepPreviousData,
    ...(options.retry && { retry: options.retry }),
  })
}
