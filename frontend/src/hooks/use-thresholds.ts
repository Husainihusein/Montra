import { useQuery } from "@tanstack/react-query"

import { getThresholds } from "@/api/thresholds"

/** While loading failed, try again this often (milliseconds). */
export const THRESHOLDS_RETRY_INTERVAL = 10_000

export const thresholdKeys = {
  all: ["thresholds"] as const,
}

/**
 * The backend's health thresholds. They only change when the backend is redeployed, so they
 * are fetched once and never considered stale. If loading fails (after the client's normal
 * retries), the query keeps retrying every 10 s until it succeeds, then stops polling.
 */
export function useThresholds() {
  return useQuery({
    queryKey: thresholdKeys.all,
    queryFn: ({ signal }) => getThresholds(signal),
    staleTime: Infinity,
    refetchInterval: (query) => (query.state.status === "error" ? THRESHOLDS_RETRY_INTERVAL : false),
  })
}
