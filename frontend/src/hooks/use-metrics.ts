import { keepPreviousData, useQuery } from "@tanstack/react-query"

import { getLatestSnapshot, getMetricHistory } from "@/api/metrics"

/** Refresh interval in milliseconds; 0 turns polling off. */
export type RefreshInterval = 0 | 5000 | 10000 | 30000

function pollEvery(intervalMs: RefreshInterval): number | false {
  return intervalMs > 0 ? intervalMs : false
}

export const metricKeys = {
  all: ["metrics"] as const,
  latest: (hostname?: string) => ["metrics", "latest", hostname ?? null] as const,
  history: (hostname: string, limit: number) => ["metrics", "history", hostname, limit] as const,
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
